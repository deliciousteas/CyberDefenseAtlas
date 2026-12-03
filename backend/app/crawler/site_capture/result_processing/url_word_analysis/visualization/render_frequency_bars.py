"""At most twenty bars, stable alphabetical ordering for tied counts."""
import seaborn as sns
from backend.app.crawler.site_capture.result_processing.url_word_analysis.visualization.chart_style import plt,NAVY,WHITE

def rank_top_words(counts,top_n=20):
    if not 1<=top_n<=20:raise ValueError('top_n must be between 1 and 20')
    return sorted(counts.items(),key=lambda item:(-item[1],item[0]))[:top_n]

def render_frequency_bars(counts,output_path,total_urls,top_n=20):
    ranking=rank_top_words(counts,top_n)
    if not ranking:raise ValueError('No words remain after filtering')
    words=[word for word,_ in ranking];values=[value for _,value in ranking]
    fig,axis=plt.subplots(figsize=(12,max(7,len(words)*0.37+2)))
    sns.barplot(x=values,y=words,color=NAVY,saturation=1,ax=axis)
    axis.set_title(f'网址路径高频词 · 前 {len(words)} 名',loc='left',fontsize=22,color=NAVY,pad=18)
    axis.set_xlabel('出现次数',fontsize=12,labelpad=12);axis.set_ylabel('')
    axis.set_xlim(0,max(values)*1.18)
    axis.tick_params(axis='y',labelsize=11,length=0);axis.tick_params(axis='x',labelsize=10,length=0)
    sns.despine(ax=axis,left=True,bottom=True)
    for bar,value in zip(axis.patches,values):axis.text(value+max(values)*0.012,bar.get_y()+bar.get_height()/2,f'{value:,}',va='center',fontsize=10,color=NAVY)
    fig.text(0.12,0.02,f'去重子页面 URL 路径词；已过滤语言、地区及停用词；未合并词形  |  URL：{total_urls:,}',fontsize=9,color=NAVY)
    fig.tight_layout(rect=(0,0.05,1,1));fig.savefig(output_path,dpi=220,bbox_inches='tight',facecolor=WHITE);plt.close(fig)
    return ranking
