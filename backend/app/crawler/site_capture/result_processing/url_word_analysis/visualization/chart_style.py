"""Shared single-hue chart style."""
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
import seaborn as sns

NAVY='#17365d'
WHITE='#ffffff'
FONT_PATH=Path('C:/Windows/Fonts/simhei.ttf')

def configure_chart_style():
    if not FONT_PATH.is_file():raise FileNotFoundError(f'Chinese font not found: {FONT_PATH}')
    font_manager.fontManager.addfont(str(FONT_PATH))
    font_name=font_manager.FontProperties(fname=str(FONT_PATH)).get_name()
    sns.set_theme(style='white',font=font_name,rc={'font.family':font_name,'axes.unicode_minus':False,'text.color':NAVY,'axes.labelcolor':NAVY,'xtick.color':NAVY,'ytick.color':NAVY,'axes.edgecolor':NAVY,'figure.facecolor':WHITE,'axes.facecolor':WHITE,'savefig.facecolor':WHITE})
