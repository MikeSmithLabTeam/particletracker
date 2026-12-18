from src.particletracker import track_gui, batchprocess
import os
import sys




if __name__ == '__main__':

    if len(sys.argv) < 2:
        raise ValueError("Expected a string argument")

    path = sys.argv[1]
    print("Received:", path)


    #settings = "E:\\RawData\\Joe\\grain_boundarys\\Triple_H\\83g\\test_tl.param"
    settings = "E:\\RawData\\Joe\\grain_boundarys\\Triple_H\\85g\\12h_static\\1htl.param"
    #settings = "E:\\RawData\\Joe\\grain_boundarys\\Triple_H\\85g\\12h_static\\1htl_1in4.param"
     


    print("\n ========\n "+ path + '  start \n ========= \n')  
    batchprocess(path+"*.MP4", settings)