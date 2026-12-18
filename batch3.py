from src.particletracker import track_gui, batchprocess
import os


if __name__ == '__main__':

  
    
    path1 = "E:\\RawData\\Joe\\grain_boundarys\\Triple_H\\83g\\12h_static\\4400_-2000\\"

    #path2 = "E:\\RawData\\Joe\\grain_boundarys\\Triple_H\\85g\\12h_static\\4400_-1500\\"    
    #path3 = "E:\\RawData\\Joe\\grain_boundarys\\Triple_H\\85g\\12h_static\\4400_-2500.MP4"

    settings = "E:\\RawData\\Joe\\grain_boundarys\\Triple_H\\85g\\12h_static\\1htl.param"
     


    
    
    print("\n ======================================\n "+ path1 + '  start \n ====================================== \n')  
    batchprocess(path1+"*.MP4", settings)