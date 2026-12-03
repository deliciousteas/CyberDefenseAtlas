<template>
<div class="workbench">
  <header class="masthead">
    <div><h1>网络防御设备知识库</h1><p>本知识库爬取 A/B 方向的网络防御设备，我们按照防御策略、防御对象构建了两层网络防御设备分类体系。</p></div>
    <span class="dataset-label">设备总数 <span>{{ taxonomy.total_devices || 0 }} 台设备</span></span>
  </header>
  <main>
    <div v-if="error" class="error" role="alert">{{ error }} <button @click="initialize">重新加载</button></div>
    <section class="toolbar" aria-label="视图与筛选">
      <div class="tabs" role="group" aria-label="视图切换">
        <button :class="{active: view === 'research'}" @click="view = 'research'" :aria-pressed="view === 'research'">设备类型统计</button>
        <button :class="{active: view === 'graph'}" @click="view = 'graph'" :aria-pressed="view === 'graph'">设备关系探索</button>
      </div>
      <button v-if="view === 'research'" class="quiet" @click="resetFilters">清除筛选</button>
    </section>
    <ExplorationView v-if="view === 'graph'" :taxonomy="taxonomy" />
    <div v-else class="workspace">
      <aside class="taxonomy-panel" aria-label="设备分类">
        <div class="panel-title"><h2>防御策略分类</h2><span>6 类策略</span></div>
        <button class="tree-root" :class="{selected: !filters.category_id}" @click="selectCategory('')">全部设备 <b>{{ taxonomy.total_devices || 0 }}</b></button>
        <div v-for="parent in primaryClasses" :key="parent.id" class="strategy-group">
          <button class="strategy" :class="{selected: filters.category_id === parent.id}" @click="selectCategory(parent.id)"><span>{{ shortStrategy(parent.name) }}</span><b>{{ parent.count }}</b></button>
          <button v-for="child in children(parent.id)" :key="child.id" class="subclass" :class="{selected: filters.category_id === child.id}" @click="selectCategory(child.id)"><span>{{ child.name }}</span><b>{{ child.count }}</b></button>
        </div>
        <div class="unclassified">待分类 <strong>{{ taxonomy.unclassified_count || 0 }}</strong></div>
      </aside>
      <section class="results-panel" :aria-busy="loading">
        <div class="results-heading"><div><p class="section-kicker">{{ view === 'research' ? '设备索引' : '设备关系' }}</p><h2>{{ selectedCategory?.name || '全部网络防御设备' }}</h2></div><span class="total">{{ total }} <small>条记录</small></span></div>
        <p v-if="selectedCategory" class="definition">{{ selectedCategory.definition }}</p>
        <div class="filters">
          <label>地区<select v-model="filters.region" @change="refresh"><option value="">全部地区</option><option v-for="name in taxonomy.regions" :key="name">{{ name }}</option></select></label>
          <label>形态<select v-model="filters.device_form" @change="refresh"><option value="">全部形态</option><option v-for="name in taxonomy.device_forms" :key="name">{{ deviceForm(name) }}</option></select></label>
          <label>厂商<select v-model="filters.manufacturer" @change="refresh"><option value="">全部厂商</option><option v-for="item in manufacturers" :key="item.name" :value="item.name">{{ item.name }}（{{ item.count }}）</option></select></label>

        </div>
        <p v-if="loading" class="state-message" role="status">正在读取设备记录…</p>
        <template v-else-if="view === 'research'">
          <div class="table-scroll"><table><thead><tr><th>设备 / 厂商</th><th>地区 / 形态</th><th>网络设备类型与防御能力</th></tr></thead><tbody>
            <tr v-for="device in devices" :key="device.device_id" :class="{current: selected?.device_id === device.device_id}">
              <td><button class="device-name" @click="selectDevice(device.device_id)">{{ device.name }}</button><span class="vendor-name">{{ device.vendor }}</span></td>
              <td>{{ device.region || '未提供' }}<span class="vendor-name">{{ deviceForm(device.device_form) }}</span></td>
              <td><span class="category-name">{{ label(device.category_id) || '未分类' }}</span><span class="capability-count">{{ [...new Set(device.capabilities.map(item => label(item.capability_id)).filter(Boolean))].join("、") || "暂无能力记录" }}</span></td>
            </tr>
          </tbody></table></div>
          <div v-if="!devices.length" class="empty-state"><h3>当前条件下没有设备</h3><p>可以清除筛选，或查看其他防御策略。</p><button @click="resetFilters">查看全部设备</button></div>
        </template>
        <div v-else class="graph-explorer">
          <label class="graph-picker">探索设备<select :value="selected?.device_id || ''" @change="selectDevice($event.target.value)"><option v-for="item in devices" :value="item.device_id" :key="item.device_id">{{ item.name }}</option></select></label>
          <p class="graph-caption">{{ selected?.name || '请从设备列表选择一条记录' }} 的直接关系</p>
          <RelationshipGraph :relations="relations" @node-select="focusGraphNode" />
          <p v-if="relations.truncated" class="muted">关系图仅展示前 12 条漏洞，完整记录见详情。</p>
        </div>
        <div class="pagination"><span>第 {{ page }} / {{ Math.max(1, Math.ceil(total/pageSize)) }} 页</span><div><button :disabled="page <= 1 || loading" @click="page--; loadDevices()">上一页</button><button :disabled="page*pageSize >= total || loading" @click="page++; loadDevices()">下一页</button></div></div>
      </section>
      <aside class="detail-panel" aria-label="设备详情与证据">
        <template v-if="selected">
          <div class="detail-heading"><p class="section-kicker">设备详情</p><h2>{{ selected.name }}</h2><p>{{ selected.vendor || selected.manufacturer }}</p></div>
          <div class="detail-body"><section v-if="graphFocus && view === 'graph'" class="node-detail"><h3>关系节点详情</h3><h4>{{ graphFocus.label }}</h4><p>{{ graphNodeDetail }}</p><button @click="graphFocus = null">收起</button></section>
            <section><h3>基本信息</h3><dl><template v-for="field in basicFields" :key="field.key"><dt>{{ field.name }}</dt><dd>{{ field.key === 'device_form' ? deviceForm(selected.device_form) : (selected[field.key] || '未提供') }}</dd></template><dt>提取置信度</dt><dd>{{ selected.metadata?.confidence || '未提供' }}</dd><dt>CVE 查询</dt><dd>{{ cveStatus(selected.cve_search?.status) }}</dd></dl></section>

            <section v-if="selected.classification?.category"><h3>防御设备类型</h3><h4>一级分类：{{ selected.classification.category.first_devices_class || "未分类" }}<br>二级分类：{{ selected.classification.category.second_devices_class || "未分类" }}</h4><p>{{ selected.classification.category.classification_reason }}</p><blockquote v-if="selected.classification.category.evidence?.quote">{{ selected.classification.category.evidence.quote }}<cite>{{ selected.classification.category.evidence.source_url }}</cite></blockquote></section>
            <section><h3>防御能力 <span>{{ displayCapabilities.length }}</span></h3><article v-for="(item,index) in displayCapabilities" :key="item.capability_id || item.capability_name || index" class="capability-evidence"><h4>{{ item.capability_name || label(item.capability_id) }}</h4><p>{{ item.classification_reason || item.reason }}</p><blockquote v-if="item.evidence?.quote">{{ item.evidence.quote }}<cite>{{ item.evidence.source_url || evidenceUrl(item.evidence.record_id) }}</cite></blockquote></article><p v-if="!displayCapabilities.length" class="muted">暂无分类能力记录。</p></section>
            <VulnerabilityPanel :device="selected" />
            <SourceEvidence :sources="selected.sources" :device-id="selected.device_id" />
          </div>
        </template>
        <div v-else class="empty-state"><h3>选择设备，核对证据</h3><p>设备的分类建议、能力和来源将在这里显示。</p></div>
      </aside>
    </div>
  </main>
</div>

</template>
<script>
import {defineAsyncComponent} from 'vue';
const RelationshipGraph=defineAsyncComponent(()=>import('./components/RelationshipGraph.vue'));
import VulnerabilityPanel from './components/VulnerabilityPanel.vue';
import SourceEvidence from './components/SourceEvidence.vue';
const ExplorationView=defineAsyncComponent(()=>import('./components/ExplorationView.vue'));
export default {
  components: {RelationshipGraph, VulnerabilityPanel, SourceEvidence, ExplorationView},
  data() {
    return { taxonomy: { classes: [], capabilities: [], manufacturers: [] },
      filters: {query:'',category_id:'',manufacturer:'',capability_id:'',cve_id:'',review_status:'',region:'',device_form:'',cve_status:''},
      devices: [], selected: null, relations: {nodes:[],edges:[]}, graphFocus: null, manufacturers: [], manufacturerSequence: 0,
      page: 1, pageSize: 20, total: 0, view: 'research', error: '', loading: false,
      requestSequence: 0, detailSequence: 0, vulnerabilityLimit: 20, openVulnerability: null, graphError: '',
      basicFields:[{key:'device_form',name:'设备形态'},
        {key:'region',name:'所在地区'},{key:'device_specs',name:'设备规格'}] };
  },
  computed: {
    primaryClasses() { return this.taxonomy.classes.filter(item => item.level === 1); },
    selectedCategory() { return this.taxonomy.classes.find(item => item.id === this.filters.category_id); },
    displayCapabilities() { return this.selected?.classification?.capability || this.selected?.capabilities || []; },
    graphNodeDetail() {
      const node=this.graphFocus;
      if(!node) return '';
      const catalog=[...this.taxonomy.classes,...this.taxonomy.capabilities].find(item=>item.id===node.id);
      if(catalog) return catalog.definition;
      if(node.kind==='vulnerability') {const item=this.selected?.vulnerabilities.find(item=>item.cve_id===node.id); return item ? this.description(item) : '';}
      return node.kind==='manufacturer' ? '设备信息所属的来源厂商。' : '当前选中的网络防御设备。';
    }
  },
  methods: {
    deviceForm(value) {return {software:'软件',hardware:'硬件','软件':'软件','硬件':'硬件'}[value] || '未提供';},
    focusGraphNode(node) {this.graphFocus=node;},
    async fetchJson(url) {
      const response = await fetch(url);
      if (!response.ok) throw new Error(`读取失败（${response.status}），请检查本地服务。`);
      return response.json();
    },
    async initialize() {
      this.error = '';
      try { this.taxonomy = await this.fetchJson('/api/taxonomy'); await Promise.all([this.loadDevices(), this.loadManufacturers()]); }
      catch(error) { this.error = error.message; }
    },
    async loadDevices() {
      const sequence = ++this.requestSequence;
      ++this.detailSequence;
      this.loading = true; this.error = ''; this.selected = null; this.relations = {nodes:[],edges:[]};
      try {
        const params = new URLSearchParams({...this.filters, page:this.page, page_size:this.pageSize});
        const result = await this.fetchJson(`/api/devices?${params}`);
        if(sequence !== this.requestSequence) return;
        this.devices = result.items; this.total = result.total;
        if (this.devices.length) await this.selectDevice(this.devices[0].device_id);
      } catch(error) { if(sequence === this.requestSequence) {this.error = error.message; this.devices=[];} }
      finally { if(sequence === this.requestSequence) this.loading = false; }
    },
    async selectDevice(id) {
      const sequence = ++this.detailSequence;
      this.graphFocus = null;
      try {
        const [detail, relations] = await Promise.all([
          this.fetchJson(`/api/devices/${encodeURIComponent(id)}`),
          this.fetchJson(`/api/devices/${encodeURIComponent(id)}/relations`)]);
        if(sequence !== this.detailSequence) return;
        this.selected = detail; this.relations = relations;
      } catch(error) { if(sequence === this.detailSequence) this.error = error.message; }
    },
    refresh() { this.page=1; this.loadDevices(); },
    async loadManufacturers() {
      const sequence=++this.manufacturerSequence;
      try { const result=await this.fetchJson(`/api/exploration?${new URLSearchParams({category_id:this.filters.category_id})}`); if(sequence===this.manufacturerSequence) this.manufacturers=result.manufacturers; }
      catch(error) { if(sequence===this.manufacturerSequence) {this.manufacturers=[]; this.error=`厂商选项加载失败：${error.message} 请重新启动知识库服务后刷新页面。`;} }
    },
    selectCategory(id) { this.filters.category_id=id; this.filters.manufacturer=''; this.loadManufacturers(); this.refresh(); },
    resetFilters() { Object.keys(this.filters).forEach(key => this.filters[key]=''); this.loadManufacturers(); this.refresh(); },
    children(id) { return this.taxonomy.classes.filter(item => item.parent_id === id); },
    label(id) { return [...this.taxonomy.classes,...this.taxonomy.capabilities].find(item => item.id === id)?.name; },
    shortStrategy(name) { return name.replace('策略型网络防御设备','策略'); },
    truncate(text, length) { return text.length > length ? text.slice(0,length)+'…' : text; },
    safeUrl(value) { try {const url=new URL(value); return ['http:','https:'].includes(url.protocol)?url.href:'#';} catch {return '#';} },
    evidenceUrl(id) { return this.selected?.sources.find(item => item.record_id === id)?.url || ''; },
    cveStatus(status) { return {matched:'已匹配',not_matched:'未匹配',products_matched:'产品核验通过',all_filtered:'结果均未通过产品核验',incomplete:'检索结果不完整',not_searched:'尚未检索',request_failed:'检索请求失败，可重试',no_results:'本次检索未找到候选',candidates_found:'已检索到候选关联'}[status] || status || '未提供'; },
    classificationStatus(status) { return {not_processed:'尚未进行分类',failed:'分类处理失败，待重试',insufficient_evidence:'证据不足，待分类',reviewed:'审核后暂未归类'}[status] || '待分类'; },
    associationLabel(status) { return {product_matched:'产品已匹配',candidate:'历史候选关联',confirmed:'证据支持的关联',rejected:'已排除关联'}[status] || status; },
    description(item) { return item.description?.find(entry => entry.lang === 'en')?.value || item.description?.[0]?.value || '未提供漏洞描述'; }
  },
  mounted() { this.initialize(); }
};
</script>
