<template>
  <p class="muted">横轴为单厂商设备数量，格内数字为厂商数。选择格子查看厂商。</p>
  <div v-if="cells.length" ref="container" class="vendor-matrix" role="img" aria-label="各地区厂商设备数量分布矩阵"></div>
  <p v-else class="muted">暂无厂商数据。</p>
  <p v-if="error" class="error" role="alert">{{ error }} <button @click="render">重试</button></p>
  <div v-if="selected" class="matrix-detail">
    <h4>{{ selected.region }} · {{ selected.bin }} 台（{{ selected.count }} 家）</h4>
    <button class="text-button" @click="selected=null">关闭名单</button>
    <ul><li v-for="item in selected.vendors" :key="item.name"><button class="text-button" :aria-pressed="company?.region===selected.region && company?.manufacturer===item.name" @click="emit('company-select',{region:selected.region,manufacturer:item.name})">{{ item.name }}：{{ item.count }} 台</button></li></ul>
  </div>
</template>
<script setup>
import {Runtime,extend} from '@antv/g2/esm/api/index';
import {litelib} from '@antv/g2/esm/lib/lite';
import {Cell} from '@antv/g2/esm/mark/cell';
const Chart=extend(Runtime,{...litelib(),'mark.cell':Cell});
import {ref,computed,watch,nextTick,onBeforeUnmount} from 'vue';
import {buildVendorMatrix,VENDOR_BINS,findVendorCell} from '../exploration_layout.mjs';
const props=defineProps({groups:{type:Array,required:true},company:{type:Object,default:null}});
const emit=defineEmits(['company-select']);
const container=ref(null),selected=ref(null),error=ref('');
const cells=computed(()=>buildVendorMatrix(props.groups));
let chart=null,generation=0;
async function render(){
  const current=++generation;chart?.destroy();chart=null;error.value='';
  await nextTick();
  if(current!==generation || !container.value || !cells.value.length) return;
  try {
    const instance=new Chart({container:container.value,autoFit:true,height:Math.max(145,new Set(cells.value.map(cell=>cell.region)).size*44+95)});
    chart=instance;
    instance.options({type:'cell',theme:'classic',data:cells.value,
      encode:{x:'bin',y:'region',color:'count'},
      scale:{x:{domain:VENDOR_BINS.map(bin=>bin.label)},color:{domainMin:0,range:['#ffffff','#173B55']}},
      style:{stroke:'#667085',lineWidth:1},
      labels:[{text:'count',position:'inside',style:{fill: datum=>datum.count>Math.max(...cells.value.map(cell=>cell.count))*0.5 ? '#ffffff' : '#173B55'}}],
      axis:{x:{title:false,labelAutoHide:false,labelAutoRotate:false},y:{title:false}},legend:false,animate:false});
    instance.on('cell:click',event=>{
      const row=event.data?.data;
      const cell=cells.value.find(item=>item.region===row?.region && item.bin===row?.bin);
      if(cell?.count) selected.value=cell;
    });
    await instance.render();
    if(current!==generation) instance.destroy();
  }catch(cause){if(current===generation){chart?.destroy();chart=null;error.value=`厂商分布图加载失败：${cause.message || cause}`;console.error(cause);}}
}
watch(()=>props.groups,()=>{selected.value=null;render();},{immediate:true});
watch(()=>[props.company,cells.value],()=>{if(props.company) selected.value=findVendorCell(cells.value,props.company);},{flush:'post',immediate:true});
onBeforeUnmount(()=>{generation++;chart?.destroy();chart=null;});
</script>
