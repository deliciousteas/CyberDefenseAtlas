<template>
  <div class="graph-actions"><button @click="graph?.fitView()">适应画布</button><span>滚轮缩放 · 拖动平移 · 点击节点查看详情</span></div>
  <p v-if="error" class="error" role="alert">{{ error }} <button @click="render">重试</button></p>
  <div ref="container" class="relation-canvas" role="region" aria-label="设备关系图"></div>
</template>
<script setup>
import {ref,watch,onMounted,onBeforeUnmount,nextTick} from 'vue';
import {createRelationshipGraph} from '../relationship_graph.js';
const props=defineProps({relations:{type:Object,required:true},selectedId:{type:String,default:''}});
const emit=defineEmits(['node-select']);
const container=ref(null), error=ref('');
let graph=null, generation=0, observer=null, observedWidth=0, resizeTimer=null, ready=false;
function selectNode(node) {
  emit('node-select',node);
}
function syncSelection() {
  if(graph && ready) graph.setElementState(Object.fromEntries(props.relations.nodes.map(entry=>[entry.id,entry.id===props.selectedId ? ['selected'] : []])));
}
async function render() {
  const current=++generation;
  ready=false;graph?.destroy();graph=null;error.value='';
  await nextTick();
  if(current!==generation || !container.value || !props.relations.nodes.length) return;
  try {
    const instance=createRelationshipGraph(container.value,props.relations,selectNode);
    graph=instance;
    await instance.render();
    if(current===generation) {ready=true;syncSelection();}
    if(current!==generation) instance.destroy();
  } catch(cause) {
    if(current===generation) {graph?.destroy();graph=null;error.value='关系图加载失败，请重试。';console.error('G6 render failed',cause);}
  }
}
watch(()=>props.relations,render);
watch(()=>props.selectedId,syncSelection);
onMounted(()=>{
  render();
  observer=new ResizeObserver(entries=>{
    const width=Math.round(entries[0].contentRect.width);
    if(!observedWidth) {observedWidth=width;return;}
    if(width && width!==observedWidth) {observedWidth=width;clearTimeout(resizeTimer);resizeTimer=setTimeout(render,150);}
  });
  if(container.value) observer.observe(container.value);
});
onBeforeUnmount(()=>{generation++;clearTimeout(resizeTimer);observer?.disconnect();graph?.destroy();graph=null;});
</script>
