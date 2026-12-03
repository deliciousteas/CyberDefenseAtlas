"""One hue: frequency controls font size and a linear white/navy blend."""
from wordcloud import WordCloud
from backend.app.crawler.site_capture.result_processing.url_word_analysis.visualization.chart_style import plt, FONT_PATH, NAVY, WHITE

def frequency_rgb(count, minimum, maximum):
    t=1.0 if maximum==minimum else (count-minimum)/(maximum-minimum)
    weight=0.35+0.65*max(0.0,min(1.0,t))
    return tuple(round(255+(value-255)*weight) for value in (23,54,93))

def render_word_cloud(counts,output_path,total_urls):
    top_counts=dict(sorted(counts.items(),key=lambda item:(-item[1],item[0]))[:80])
    if not top_counts:raise ValueError('No words remain after filtering')
    minimum,maximum=min(top_counts.values()),max(top_counts.values())
    cloud=WordCloud(font_path=str(FONT_PATH),width=2000,height=1050,background_color=WHITE,max_words=80,random_state=42,prefer_horizontal=0.9,collocations=False,relative_scaling=1.0,min_font_size=8)
    cloud.generate_from_frequencies(top_counts)
    def color(word,**kwargs):
        red,green,blue=frequency_rgb(top_counts[word],minimum,maximum)
        return f'rgb({red},{green},{blue})'
    cloud.recolor(color_func=color,random_state=42)
    fig,axis=plt.subplots(figsize=(12,7))
    fig.subplots_adjust(left=0.02,right=0.98,top=0.88,bottom=0.12)
    axis.imshow(cloud,interpolation='bilinear');axis.axis('off')
    axis.set_title('网址路径词云',loc='left',fontsize=23,color=NAVY,pad=20)
    fig.text(0.04,0.045,f'展示前 {len(cloud.layout_)} 个词；字号随词频增大，颜色深浅与词频线性映射',fontsize=10,color=NAVY)
    fig.text(0.04,0.015,f'去重子页面：{total_urls:,} 个；已过滤语言、地区及停用词；未合并词形',fontsize=9,color=NAVY)
    fig.savefig(output_path,dpi=220,bbox_inches='tight',facecolor=WHITE);plt.close(fig)
    return {'requested_words':len(top_counts),'rendered_words':len(cloud.layout_),'minimum_frequency':minimum,'maximum_frequency':maximum,'base_color':NAVY,'white_blend_weight':[0.35,1.0],'random_state':42}
