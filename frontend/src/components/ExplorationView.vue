<template>
  <div class="exploration-layout">
    <section class="exploration-main">
      <h2>设备关系探索</h2>
      <p class="muted">按地区聚合厂商；节点越大、离所属地区中心越近，表示设备数量越多。碰撞避让可能影响实际距离。点击节点查看统计。</p>
      <p v-if="result.groups.length" class="muted">节点半径：<template v-if="sizeLegend.min === sizeLegend.max">{{ sizeLegend.min }} 台 → 11.5 px</template><template v-else>{{ sizeLegend.min }} 台 → 5 px；{{ sizeLegend.max }} 台 → 18 px</template>。</p>
      <p v-if="error" class="error" role="alert">{{ error }} <button @click="load">重试</button></p>
      <p v-if="loading" role="status">正在读取统计…</p>
      <template v-else-if="result.total">
        <RelationshipGraph :relations="graph" :selected-id="selectedNodeId" @node-select="selectNode" />
      </template>
      <p v-else class="empty-state">当前筛选条件下没有设备。</p>
      <div class="exploration-filters">
        <label>地区<select v-model="filters.region" @change="load"><option value="">全部地区</option><option v-for="name in taxonomy.regions" :key="name">{{ name }}</option></select></label>
        <label>形态<select v-model="filters.device_form" @change="load"><option value="">全部形态</option><option v-for="name in taxonomy.device_forms" :key="name" :value="name">{{ formLabel(name) }}</option></select></label>
        <button @click="reset">重置</button>
      </div>
    </section>
    <aside class="exploration-detail">
      <h2>{{ selected?.label || '整体统计' }}</h2>
      <p>设备数量：{{ selectedCount }}</p>
      <h3>形态分布</h3><div v-for="row in forms" :key="row.name" class="stat-row"><span>{{ row.name }}</span><i :style="{width: barWidth(row.count)}"></i><b>{{ row.count }}</b></div>
      <h3>厂商分布</h3><VendorChart :groups="chosenGroups" :company="company" @company-select="selectCompany" />
      <div v-if="company"><h3>{{ company.manufacturer }} · {{ company.region }} 设备列表（{{ deviceTotal }}）</h3>
        <p v-if="deviceLoading" role="status">正在读取设备…</p>
        <p v-else-if="!devices.length" class="muted">当前条件下没有设备。</p>
        <div ref="deviceList" class="exploration-device-list" tabindex="0" aria-label="设备列表，可上下滚动"><button v-for="item in devices" :key="item.device_id" class="exploration-device" :aria-pressed="device?.device_id===item.device_id" @click="openDevice(item.device_id)">{{ item.name }}（{{ formLabel(item.device_form) }}）</button></div>
        <div><button :disabled="page<=1 || deviceLoading" @click="page--; loadDevices()">上一批</button><span> {{ page }} / {{ Math.max(1,Math.ceil(deviceTotal/50)) }} </span><button :disabled="page*50>=deviceTotal || deviceLoading" @click="page++; loadDevices()">下一批</button></div>
      </div>
      <section v-if="device" class="exploration-device-detail">
        <h3>{{ device.name }}</h3><p>{{ device.vendor || device.manufacturer }}</p>
        <p>地区：{{ device.region || '未提供' }}　形态：{{ formLabel(device.device_form) }}</p>
        <p>设备类型：{{ device.classification?.category?.first_devices_class || '未分类' }} / {{ device.classification?.category?.second_devices_class || '未分类' }}</p>
        <p>防御能力：{{ (device.classification?.capability || []).map(item => item.capability_name || label(item.capability_id)).filter(Boolean).join('、') || '暂无能力记录' }}</p>
        <VulnerabilityPanel :device="device" /><SourceEvidence :sources="device.sources" :device-id="device.device_id" />
      </section>
      <button v-if="selected || company" @click="back">返回概览</button>
    </aside>
  </div>
</template>
<script setup>
import {ref, computed, onMounted, defineAsyncComponent, nextTick} from 'vue';
const RelationshipGraph=defineAsyncComponent(()=>import('./RelationshipGraph.vue'));
const VulnerabilityPanel=defineAsyncComponent(()=>import('./VulnerabilityPanel.vue'));
const SourceEvidence=defineAsyncComponent(()=>import('./SourceEvidence.vue'));
const VendorChart=defineAsyncComponent(()=>import('./VendorChart.vue'));
import {buildExplorationGraph,vendorNodeId} from '../exploration_layout.mjs';
const props=defineProps({taxonomy:{type:Object,required:true}});
const deviceList=ref(null);
const filters=ref({region:'',device_form:''}), result=ref({total:0,groups:[]}), selected=ref(null), company=ref(null), device=ref(null), devices=ref([]), page=ref(1), deviceTotal=ref(0), deviceLoading=ref(false), loading=ref(false), error=ref('');
let sequence=0, detailSequence=0;
const formLabel=value=>({software:'软件',hardware:'硬件'}[value] || value || '未提供');
const label=id=>props.taxonomy.capabilities?.find(item=>item.id===id)?.name;
const chosenGroups=computed(()=>result.value.groups.filter(g=>!selected.value || g.region===selected.value.region));
const selectedNodeId=computed(()=>company.value ? vendorNodeId(company.value.region,company.value.manufacturer) : selected.value?.id || '');
const selectedCount=computed(()=>chosenGroups.value.reduce((n,g)=>n+g.count,0));
function rows(values) {return Object.entries(values).map(([name,count])=>({name,count})).sort((a,b)=>b.count-a.count || a.name.localeCompare(b.name));}
const forms=computed(()=>{const v={}; for(const g of chosenGroups.value) for(const [name,count] of Object.entries(g.forms)) v[name]=(v[name]||0)+count; return rows(v);});
const barWidth=count=>`${selectedCount.value ? Math.max(2,count/selectedCount.value*100) : 0}%`;
const graph=computed(()=>buildExplorationGraph(result.value.groups));
const sizeLegend=computed(()=>{const counts=result.value.groups.map(group=>group.count);return {min:Math.min(...counts),max:Math.max(...counts)};});
async function json(url){const response=await fetch(url);if(!response.ok) throw new Error(response.status===404 ? '接口不存在，请重新启动知识库服务后刷新页面。' : `读取失败（${response.status}）`);return response.json();}
async function load(){const current=++sequence;loading.value=true;error.value='';back();try{const data=await json(`/api/exploration?${new URLSearchParams(filters.value)}`);if(current===sequence) result.value=data;}catch(e){if(current===sequence) error.value=e.message;}finally{if(current===sequence) loading.value=false;}}
function back(){selected.value=null;company.value=null;device.value=null;devices.value=[];deviceLoading.value=false;page.value=1;detailSequence++;}
function selectNode(node){if(node.kind==='region'){back();selected.value=node;}else {selected.value={kind:'region',region:node.region,label:node.region,id:JSON.stringify(['region',node.region])};selectCompany({region:node.region,manufacturer:node.manufacturer});}}
function selectCompany(value){company.value=value;device.value=null;devices.value=[];deviceTotal.value=0;page.value=1;detailSequence++;loadDevices();}
function reset(){filters.value={region:'',device_form:''};load();}
async function loadDevices(){const current=++detailSequence;deviceLoading.value=true;device.value=null;try{const params=new URLSearchParams({...filters.value,region:company.value.region,manufacturer:company.value.manufacturer,page:page.value,page_size:50});const data=await json(`/api/devices?${params}`);if(current===detailSequence){devices.value=data.items;deviceTotal.value=data.total;await nextTick();if(current===detailSequence && deviceList.value) deviceList.value.scrollTop=0;}}catch(e){if(current===detailSequence)error.value=e.message;}finally{if(current===detailSequence)deviceLoading.value=false;}}
async function openDevice(id){const current=++detailSequence;try{const data=await json(`/api/devices/${encodeURIComponent(id)}`);if(current===detailSequence) device.value=data;}catch(e){if(current===detailSequence)error.value=e.message;}}
onMounted(load);
</script>
