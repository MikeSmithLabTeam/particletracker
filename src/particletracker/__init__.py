from PyQt6.QtWidgets import *
from PyQt6.QtCore import *
import sys, os

from particletracker.general.filehandling import BatchProcess

from particletracker.suppress_warnings import *
from particletracker.project import PTWorkflow
from particletracker.gui.main_gui import MainWindow


import time


def track_gui(movie_filename=None, settings_filename=None, data_dir=None):
    '''
    track_gui is a simple function that launches the main gui tracking window.

    Parameters
    ----------
    movie: optional path to movie to process if not specified a dialogue window prompts user to navigate to file.
    settings: optional path to .param settings config file, if not set a default config file is automatically generated using create_param_file in general.param_file_creator
    data_dir: optional path to data directory, if not set defaults to testdata folder in particletracker repo. This is used as the initial directory for the file dialogues.
    
    Returns None
    -------

    '''
    if data_dir is not None:
        os.environ["PARTICLETRACKER_DATA"] = str(data_dir)

    os.environ["QT_AUTO_SCREEN_SCALE_FACTOR"] = "1"

    app = QApplication(sys.argv)
    
    if hasattr(Qt, 'AA_EnableHighDpiScaling'):
        app.setAttribute(Qt.AA_EnableHighDpiScaling, True)

    if hasattr(Qt, 'AA_UseHighDpiPixmaps'):
        app.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    
    screen_size = app.primaryScreen().size()
    
    window = MainWindow(
        movie_filename=movie_filename,
        settings_filename=settings_filename, screen_size=screen_size)
    window.show()
    #Start event loop
    
    app.exec()





def batchprocess(moviefilter, settings_filename=None, data_dir=None):
    '''
    batchprocess enables you to process all files specified with a filefilter using a single settings.param file

    Parameters
    ----------
    filefilter: This is a full filename including filepath which may include wildcard characters
    paramfile: This is a full filename including filepath for a .param config file

    Returns None
    -------

    '''
    if data_dir is not None:
        os.environ["PARTICLETRACKER_DATA"] = str(data_dir)

    for filename in BatchProcess(moviefilter):
        tracker = PTWorkflow(video_filename=filename, param_filename=settings_filename)
        try:
            tracker.process()
        finally:
            tracker.close()


