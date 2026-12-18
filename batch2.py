from src.particletracker import track_gui, batchprocess
import os


if __name__ == '__main__':

  
    #path = "E:\\RawData\\Joe\\grain_boundarys\\Triple_H\\playing_with_fitting\\87_part_0.MP4"
    path0 = "E:\\RawData\\Joe\\grain_boundarys\\Triple_H\\playing_with_fitting\\85_part_0.MP4"
    path1 = "E:\\RawData\\Joe\\grain_boundarys\\Triple_H\\playing_with_fitting\\86_part_0.MP4"
    path2 = "E:\\RawData\\Joe\\grain_boundarys\\Triple_H\\playing_with_fitting\\87_part_0.MP4"
    #path2 = "E:\\RawData\\Joe\\grain_boundarys\\Triple_H\\87p25g\\12h_static\\4400_-2500\\"

    #path2 = "E:\\RawData\\Joe\\grain_boundarys\\Triple_H\\85g\\12h_static\\4400_-1500\\"    
    #path3 = "E:\\RawData\\Joe\\grain_boundarys\\Triple_H\\85g\\12h_static\\4400_-2500.MP4"

    #settings = "E:\\RawData\\Joe\\grain_boundarys\\Triple_H\\87g\\12h_static\\4400_-2500\\oldpttest\\set.param"
     
    settings = "E:\\RawData\\Joe\\grain_boundarys\\Triple_H\\playing_with_fitting\\contour.param"

    pathlist = [path0, path1, path2]

    for path in pathlist:
        print("\n ======================================\n "+ path + '  start \n ====================================== \n')  
        batchprocess(path, settings)

    # print("\n ======================================\n "+ path2 + '  start \n ====================================== \n')  
    # batchprocess(path2+"*.MP4", settings)

    # track_gui(movie_filename=path0,settings_filename=settings)