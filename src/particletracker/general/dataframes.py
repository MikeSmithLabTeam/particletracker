from functools import lru_cache
import functools
import pandas as pd
import numpy as np
import os
import pyarrow as pa
import pyarrow.parquet as pq

from ..customexceptions import error_with_hint


class DataManager:
    """Manages data files and caching for particle tracking workflow"""

    def __init__(self, base_filename=None, lock_part=-1):
        # If this is an image sequence base_filename will terminate in an astrix which we remove.
        base_path, base_filename = os.path.split(
            base_filename.replace('*', ''))
        self.base_filename = base_path + '/_temp/' + base_filename
        self.temp_filename = self.base_filename + '_temp.parquet'
        self.temp_aux_filename = self.base_filename + '_temp_aux.parquet'
        self._stores = [None, None, None, None]  # _track, _link, _postprocess, _auxiliary
        self.update_lock(lock_part=lock_part)

    def update_lock(self, lock_part=-1):
        DataRead.lock_part = lock_part
        self.clear_data()

    @property
    def track_store(self):
        """Lazy loading of tracking data"""
        if self._stores[0] is None:
            self._stores[0] = DataRead(
                    f"{self.base_filename}_track.parquet",
                    self.temp_filename,
                    output_filename=f"{self.base_filename}_link.parquet",
                    store_index=0)
        return self._stores[0]

    @property
    def link_store(self):
        """Lazy loading of tracking data"""
        if self._stores[1] is None:
            self._stores[1] = DataRead(
                    f"{self.base_filename}_link.parquet",
                    self.temp_filename,
                    output_filename=f"{self.base_filename}_postprocess.parquet",
                    store_index=1)
        return self._stores[1]

    @property
    def post_store(self):
        """Lazy loading of tracking data"""
        if self._stores[2] is None:
            self._stores[2] = DataRead(
                    f"{self.base_filename}_postprocess.parquet",
                    self.temp_filename,
                    output_filename=None,
                    store_index=2)
        return self._stores[2]
    
    @property
    def aux_store(self):
        """Lazy loading of arbitrary/extensible non-particle frame data"""
        if self._stores[3] is None:
            self._stores[3] = DataRead(
                f"{self.base_filename}_aux.parquet",
                self.temp_aux_filename,
                output_filename=f"{self.base_filename}_aux.parquet",
                store_index=3
            )
        return self._stores[3]
    
    
    def update_store(self, store_index: int, updated_store):
        """
        Replaces the old DataRead instance at the given index with the new, 
        updated instance provided by the PandasWidget.
        """
        self._stores[store_index] = updated_store

    def clear_data(self):
        """Clear all data caches"""
        for idx, store in enumerate(self._stores):
            if idx > DataRead.lock_part:
                if store is not None:
                    store.clear_df()
                    store.clear_temp_df()
                    #self._stores[idx] = None


class DataRead:
    """Enhanced DataStore with caching"""
    lock_part = -1

    def __init__(self, read_filename, temp_filename, output_filename=None, store_index=0):
        """
        Initialize DataStore for reading and combining dataframes to be outputted and written to a different DataStore.

        Parameters
        ----------
        read_filename : str
            Path to full input HDF5 file
        temp_filename : str
            Path to temporary HDF5 file
        output_filename : str
            Path to output_filename
        store_index : str
            index indicating whether this is for tracking (0), linking (1) or postprocessing (2)
        """
        self.read_filename = read_filename
        self.temp_filename = temp_filename
        self.output_filename = output_filename
        self.store_index = store_index
        self._df = None
        self._temp_df = None

    @property
    def df(self):
        """Returns full dataframe. Loads lazily."""
        if self._df is None:
            self._df = self._load(full=True)
        return self._df

    @property
    def temp_df(self):
        """Returns temporary dataframe. Loads lazily"""
        if self._temp_df is None:
            self._temp_df = self._load(full=False)
        return self._temp_df

    def _load(self, full=False):
        """internal loading method"""
        try:
            if full:
                df = pd.read_parquet(self.read_filename,engine="pyarrow",dtype_backend="pyarrow")
            else:
                df = pd.read_parquet(self.temp_filename,engine="pyarrow", dtype_backend="pyarrow")
            if not df.index.is_monotonic_increasing:
                df.sort_index(inplace=True)
            return df  
        except Exception as e:
            print(f'Error loading file: {e}')
            return pd.DataFrame()
    
    def get_df(self, f_index=None):
        """Returns single frame from the whole dataframe in _df.

        Parameters
        ----------
        f_index : int        

        Returns
        -------
        pd.DataFrame
        """
        assert f_index is not None, 'If you want full df use .df property'

        df=self.df        
        try:
            frame_data = df.loc[f_index]
            if isinstance(frame_data, pd.Series):
                # If only one row, convert to DataFrame
                frame_data = frame_data.to_frame().T
        except KeyError:
            frame_data = df.iloc[0:0]
            print(f'Frame {f_index} not found in data')
        return frame_data

    def clear_df(self):
        self._df = None
    
    def clear_temp_df(self):
        self._temp_df = None


def df_single(func):
    """df_single decorator is designed to send a single frame of the data to a function"""
    @functools.wraps(func)
    def wrapper_param_format(*args, **kwargs):
        df = args[0]
        new_args = (df.loc[kwargs['f_index']],) + args[1:]
        
        return func(*new_args, **kwargs)
    return wrapper_param_format


def df_range(func):
    """df_range decorator is designed to send a range of frames of the data to a function"""
    @functools.wraps(func)
    def wrapper_param_format(*args, **kwargs):
        df = args[0]

        f_index = kwargs['f_index']
        parameters = kwargs['parameters']
        if 'output_name' in parameters.keys():
            output_name = parameters['output_name']
            if output_name not in df.columns:
                df[output_name] = np.nan

        span = parameters['span']

        if f_index is not None:
            # Calculate minimum required frame range for rolling operations
            half_span = np.floor(span / 2)
            start = max(f_index - half_span, df.index.min())
            finish = min(f_index + half_span, df.index.max())
        else:
            # For full dataset processing, use all frames
            start = df.index.min()
            finish = df.index.max()
        
        if 'column_name' in parameters.keys():
            #Used in postprocessing for rolling averages etc
            new_args = (df.loc[start:finish],) + args[1:]  # column
        else:
            #Used in annotation for trajectories
            new_args = (df.loc[start:finish, [parameters['x_column'], parameters['y_column'],'particle']],) + args[1:]  # column
        return func(*new_args, **kwargs)
    return wrapper_param_format


class DataWrite:

    def __init__(self, output_filename, flush_size=500):
        """Initialize output file for writing"""
        self._output_file = output_filename.replace('*', '')
        self._output_frames = []
        self._output_df = None
        self._flush_size = flush_size
        self._part_files = []

    def write_data(self, df, f_index=None):
        """
        Write data to output buffer, ignoring empty DataFrames.
        Flushes to temporary Parquet chunks every `flush_size` frames
        to keep memory usage bounded on long movies.
        """
        if df is None or df.empty:
            return  # Skip writing if there's no data

        if f_index is None:
            # Store whole DataFrame
            self._output_df = df
        else:
            merged_df = df.copy()

            if len(self._output_frames) > 0:
                # Get existing columns and data from previous frames
                existing_frame = self._output_frames[-1]
                missing_cols = existing_frame.columns.difference(df.columns)

                # Add missing columns from existing frame, preserving data
                for col in missing_cols:
                    merged_df[col] = np.nan

            # Set frame index and append
            merged_df.index = pd.Index(
                [f_index] * len(merged_df), name='frame')
            self._output_frames.append(merged_df)
            self._output_df = None

            if len(self._output_frames) >= self._flush_size:
                self._flush_chunk()

    def _flush_chunk(self):
        """Flush buffered frames to a temporary Parquet part file."""
        if not self._output_frames:
            return
        chunk_df = pd.concat(self._output_frames)
        self._output_frames.clear()
        if chunk_df.empty:
            return
        part_path = f"{self._output_file}.part_{len(self._part_files)}.parquet"
        chunk_df.to_parquet(part_path, engine="pyarrow")
        self._part_files.append(part_path)

    def _cleanup_parts(self):
        for part_path in self._part_files:
            if os.path.exists(part_path):
                try:
                    os.remove(part_path)
                except OSError:
                    pass
        self._part_files = []

    def close_output(self):
        """Save accumulated data and close output file, skipping if empty"""
        try:
            if self._output_df is not None and not self._output_df.empty:
                print("close", self)
                self._output_df.to_parquet(self._output_file, engine="pyarrow")
            elif self._part_files:
                self._flush_chunk()
                schemas = [pq.read_schema(p) for p in self._part_files]
                unified_schema = pa.unify_schemas(schemas)
                with pq.ParquetWriter(self._output_file, unified_schema) as writer:
                    for part_path in self._part_files:
                        table = pq.read_table(part_path)
                        if table.schema != unified_schema:
                            table = table.cast(unified_schema)
                        writer.write_table(table)
            elif self._output_frames:
                final_df = pd.concat(self._output_frames)
                if not final_df.empty:
                    final_df.to_parquet(self._output_file, engine="pyarrow")
        except Exception as e:
            print(f'Error in writing data: {e}')
            raise
        finally:
            self._cleanup_parts()
            self._output_df = None
            self._output_frames = []
            self._output_file = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close_output()
        return None


def combine_data_frames(df, modified_df):
    """
    Merges single-frame modified data (modified_df) back into 
    the multi-frame main DataFrame (df) by deleting the old frame
    and replacing it with the new data.

    Args:
        df (pd.DataFrame): The multi-frame DataFrame (the main data store).
        modified_df (pd.DataFrame): The single-frame DataFrame with modifications
                                    (which may have a different number of rows).

    Returns:
        pd.DataFrame: The updated DataFrame.
    """
    if modified_df.empty:
        return df.copy(deep=False) 

    frame_idx = modified_df.index[0]
    retained_df = df[df.index != frame_idx] 
    updated_df = pd.concat([retained_df, modified_df])
    updated_df.index.name='frame'
    updated_df.sort_index(inplace=True)
    return updated_df


def add_to_aux_frame_df(
    df: pd.DataFrame, 
    f_index: int, 
    entity_type: str, 
    coords, 
) -> pd.DataFrame:
    """
    Appends a new geometric entity to a frame's DataFrame, standardising 
    all coordinate entries into a uniform list-of-lists format for Parquet compatibility.
    """
    # 1. Clean and standardise coordinates
    clean_coords = []
    if coords is not None:
        is_single_point = (
            isinstance(coords, (list, tuple, np.ndarray)) 
            and len(coords) == 2 
            and not isinstance(coords[0], (list, tuple, np.ndarray))
        )
        
        if is_single_point:
            clean_coords = [[float(coords[0]), float(coords[1])]]
        else:
            for pt in coords:
                if len(pt) >= 2:
                    clean_coords.append([float(pt[0]), float(pt[1])])

    # 2. Build the new row as a clean DataFrame with 'frame' as an explicit column first, 
    # then set it as index to guarantee uniform structure.
    new_row = pd.DataFrame({
        'frame': [f_index],
        'entity_type': pd.Series([entity_type], dtype='string'),
        'entity_id': pd.Series([0], dtype='int64'),
        'coords': [clean_coords]
    }).set_index('frame')

    if df.empty:
        return new_row

    # 3. Normalise incoming df so 'frame' is consistently an index if it exists as a column
    work_df = df.copy()
    if 'frame' in work_df.columns and work_df.index.name != 'frame':
        work_df = work_df.set_index('frame')

    # 4. Calculate next_id strictly within this specific frame and entity type
    if not work_df.empty and 'entity_type' in work_df.columns and 'entity_id' in work_df.columns:
        # Check rows matching both the current frame index and the entity type
        frame_matches = work_df[work_df.index == f_index]
        if not frame_matches.empty:
            type_matches = frame_matches[frame_matches['entity_type'] == entity_type]
            if not type_matches.empty:
                next_id = int(type_matches['entity_id'].max()) + 1
                new_row['entity_id'] = next_id

    # 5. Safe concatenation aligning index structures
    return pd.concat([work_df, new_row], axis=0)