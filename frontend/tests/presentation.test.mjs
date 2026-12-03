import {test} from 'node:test';
import assert from 'node:assert/strict';
import {groupSources,affectedConditions,affectedDevices,vulnerabilityMetrics,weaknessDescriptions} from '../src/presentation_helpers.mjs';

test('合并相同描述，信源链接与置信度分别去重且不改写来源',()=>{
  const source={description:'设备  描述',url:'https://example.com',product_name_confidence:0.9,product_description_confidence:0.8};
  const groups=groupSources([source,{...source},{...source,url:'https://another.example.com'}]);
  assert.equal(groups.length,1);assert.equal(groups[0].links.length,2);assert.equal(groups[0].links[0].confidences.length,1);
  assert.equal(source.description,'设备  描述');
});
test('保留影响配置的逻辑运算、环境条件及版本边界',()=>{
  const conditions=affectedConditions({affected:[{operator:'AND',nodes:[{cpeMatch:[{criteria:'cpe:a',vulnerable:true,versionEndExcluding:'3.0'}]},{cpeMatch:[{criteria:'cpe:b',vulnerable:false}]}]}]});
  assert.match(conditions[0],/且/);assert.match(conditions[0],/不含/);assert.match(conditions[0],/环境条件/);
});
test('保留多来源评分以及零分',()=>{
  const metrics=vulnerabilityMetrics({metrics:{cvssMetricV31:[{source:'A',cvssData:{baseScore:0,version:'3.1'}},{source:'B',cvssData:{baseScore:8.1}}]}});
  assert.equal(metrics.length,2);assert.equal(metrics[0].score,0);assert.equal(metrics[1].source,'B');
});
test('从 CPE 展示 vendor 和 version，保留版本范围并区分环境条件',()=>{
  const rows=affectedDevices({affected:[{nodes:[{cpeMatch:[{criteria:'cpe:2.3:a:f5:big\\:ip:*:*:*:*:*:*:*:*',vulnerable:true,versionEndExcluding:'17.0'},{criteria:'cpe:2.3:o:vendor:os:1.0:*:*:*:*:*:*:*',vulnerable:false}]}]}]});
  assert.equal(rows[0].vendor,'f5');assert.equal(rows[0].device,'big:ip');assert.match(rows[0].versions,/17.0/);assert.equal(rows[1].status,'环境条件');
});
test('优先采用官方 CNA affected，不自动推断当前设备受影响',()=>{
  const rows=affectedDevices({cve_record:{containers:{cna:{affected:[{vendor:'厂商',product:'设备',versions:[{version:'1.0',lessThan:'2.0',status:'affected'}]}]}}}});
  assert.equal(rows[0].vendor,'厂商');assert.match(rows[0].versions,/2.0/);assert.equal(rows[0].source,'CVE CNA affected');
});


test('新 CVE 字段保留文字范围、评分来源及单一置信度',()=>{
  const item={affected_devices:[{name:'Guard',vendor:'Vendor',affected_ranges:'低于 2 的版本受影响'}],CWE:['CWE-427'],CVSS:[{score:7.1,severity:'HIGH',specification:'4.0',source:'CNA',vector:'V'}]};
  assert.equal(affectedDevices(item)[0].versions,'低于 2 的版本受影响');
  assert.equal(vulnerabilityMetrics(item)[0].version,'4.0');
  assert.deepEqual(weaknessDescriptions(item),['CWE-427']);
  assert.equal(groupSources([{url:'https://example.com',description:'Guard',confidence:'高'}])[0].links[0].confidences[0].overall,'高');
});
