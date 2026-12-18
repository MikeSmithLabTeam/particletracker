from tqdm import tqdm
import os

import numpy as np

from labvision.video import WriteVideo
from labvision.images.basics import display

from . import annotation_methods as am
from ..general.parameters import get_method_name, get_param_val, get_method_key, get_span



class TrackingAnnotator:

    def __init__(self, parameters=None, vidobject=None, data=None,frame=None, framerate=50):
        self.parameters = parameters
        self.cap = vidobject
        self.data=data
        self.pp_store = data.post_store
        self.aux_store = data.aux_store
        self.output_filename = self.cap.filename[:-4] + '_annotate.mp4'

    def annotate(self, f_index=None, lock_part=-1):  
        print("Annotating...") 
        video_output = get_param_val(self.parameters['config']['video_output']['output'])
        
        #If no movie is requested and processing whole then return nothing
        if f_index is None and not video_output:
            return None
        
        #If whole movie and want video
        if f_index is None and video_output:
            scale= get_param_val(self.parameters['config']['video_output']['scale'])
            output_vid=WriteVideo(self.output_filename, frame=self.cap.read_frame(n=0), scale=scale)

        #whole movie
        if f_index is None:
            start = self.cap.frame_range[0]
            stop = self.cap.frame_range[1]
            step = self.cap.frame_range[2]
            df = self.pp_store.df
            aux_df = self.aux_store.df
        else:
            start=f_index
            stop=f_index+1
            step=1
            #If postprocessing is locked read the full dataframe _postprocess.parquet otherwise use _temp.parquet
            if lock_part==2:
                df = self.pp_store.df
                aux_df = self.aux_store.df
                create_temp_hdf(self.pp_store, f_index)
            else:
                self.pp_store.clear_temp_df()
                df = self.pp_store.temp_df
                self.aux_store.clear_temp_df()
                aux_df = self.aux_store.temp_df

        self.cap.set_frame(start)

        auxiliary_methods = ['plot_tj_gb']
        max_span = get_span(self.parameters['annotate'])
        has_df_index = not df.empty
        has_aux_index = aux_df is not None and not aux_df.empty

        try:
            #Do the annotation
            for f in tqdm(range(start, stop, step), 'Annotating'):
                frame = self.cap.read_frame()
                
                try:
                    if has_df_index:
                        if max_span > 1:
                            df_slice = df.loc[max(0, f - max_span):f + max_span].copy()
                        elif f in df.index:
                            df_slice = df.loc[[f]].copy()
                        else:
                            df_slice = df.iloc[0:0]
                    else:
                        df_slice = df

                    if has_aux_index and f in aux_df.index:
                        aux_slice = aux_df.loc[[f]].copy()
                    elif aux_df is not None:
                        aux_slice = aux_df.iloc[0:0]
                    else:
                        aux_slice = aux_df

                    for method in self.parameters['annotate']['annotate_method']:
                        method_name, call_num = get_method_name(method)
                        if method_name in auxiliary_methods:
                            # Auxiliary methods take the current frame/df and return the populated auxiliary DataFrame
                            frame = getattr(am, method_name)(aux_slice, frame, f_index=f, parameters=self.parameters, call_num=call_num, section='annotate')
                        else:
                            frame = getattr(am, method_name)(df_slice, frame, f_index=f, parameters=self.parameters, call_num=call_num, section='annotate')
                except:
                    print('No data to annotate')

                if f_index is None and video_output:
                    output_vid.add_frame(frame)
        finally:
            if f_index is None and video_output:
                output_vid.close()

        # return annotated frame
        if f_index is None and video_output:
            print('Annotation complete')
        else:
            return frame

def create_temp_hdf(pp_store, f_index):
    df = pp_store.get_df(f_index=f_index)
    df.to_parquet(pp_store.temp_filename, engine="pyarrow")