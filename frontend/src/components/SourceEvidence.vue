<template>
  <section>
    <h3>来源依据 <span>{{ sourceGroups.length }}</span></h3>
    <details v-for="(source,index) in sourceGroups" :key="`${source.description}-${index}`" class="source-evidence">
      <summary>{{ source.description || '设备描述未提供' }}</summary>
      <div v-for="link in source.links" :key="link.url" class="source-link">
        <a :href="safeUrl(link.url)" target="_blank" rel="noopener noreferrer">打开来源网页</a>
        <span class="source-url">{{ link.url }}</span>
        <button v-for="item in link.sources" :key="item.record_id" class="text-button" @click="loadSource(item.record_id)">
          {{ openRecordId === item.record_id ? '收起本地正文' : '查看本地正文' }}
        </button>
        <pre v-if="openRecordId && link.sources.some(item => item.record_id === openRecordId)" class="source-content">{{ sourceContent }}</pre>
        <p v-for="(confidence,confidenceIndex) in link.confidences" :key="confidenceIndex" class="muted">提取置信度：{{ confidence.overall ?? '未提供' }}</p>
      </div>
    </details>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
  </section>
</template>
<script setup>
import {computed,ref,watch} from 'vue';
import {groupSources} from '../presentation_helpers.mjs';
const props=defineProps({sources:{type:Array,default:()=>[]},deviceId:{type:String,required:true}});
const sourceGroups=computed(()=>groupSources(props.sources));
const openRecordId=ref(''),sourceContent=ref(''),error=ref('');
watch(()=>props.deviceId,()=>{openRecordId.value='';sourceContent.value='';error.value='';});
const safeUrl=value=>{try{const url=new URL(value);return ['http:','https:'].includes(url.protocol)?url.href:'#';}catch{return '#';}};
async function loadSource(recordId){
  if(openRecordId.value===recordId){openRecordId.value='';sourceContent.value='';return;}
  openRecordId.value=recordId;sourceContent.value='';error.value='';
  try{
    const response=await fetch(`/api/devices/${encodeURIComponent(props.deviceId)}/sources/${encodeURIComponent(recordId)}/content`);
    if(!response.ok) throw new Error(`读取来源正文失败（${response.status}）`);
    const result=await response.json();sourceContent.value=result.content;
  } catch(cause){error.value=cause.message;}
}
</script>
