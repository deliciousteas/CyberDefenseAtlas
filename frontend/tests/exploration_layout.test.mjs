import {test} from 'node:test';
import assert from 'node:assert/strict';
import {buildExplorationGraph, visibleVendors, forceLayoutOptions, buildVendorMatrix, vendorNodeId, findVendorCell} from '../src/exploration_layout.mjs';
import {D3ForceLayout} from '@antv/layout';

test('每个地区按本地区数量独立映射目标距离与节点尺寸', () => {
  const graph=buildExplorationGraph([
    {region:'美国',manufacturer:'甲',count:10}, {region:'美国',manufacturer:'乙',count:2},
    {region:'台湾',manufacturer:'甲',count:2}, {region:'台湾',manufacturer:'丙',count:2}
  ]);
  const nodes=graph.nodes.filter(n=>n.kind==='manufacturer');
  assert.ok(nodes[0].targetDistance < nodes[1].targetDistance);
  assert.ok(nodes[0].size > nodes[1].size);
  assert.equal(nodes[2].targetDistance,nodes[3].targetDistance);
  assert.equal(new Set(nodes.map(n=>n.id)).size,4);
  assert.equal(buildExplorationGraph([]).nodes.length,0);
});

test('力导向引擎能读取节点大小和边距离并产生有效坐标', async () => {
  const data=buildExplorationGraph([{region:'美国',manufacturer:'甲',count:10},{region:'美国',manufacturer:'乙',count:1}]);
  const nodes=data.nodes.map((node,i)=>({id:node.id,data:node,x:i*20,y:i*20}));
  const edges=data.edges.map((edge,i)=>({id:String(i),source:edge.source,target:edge.target,data:edge}));
  const layout=new D3ForceLayout({...forceLayoutOptions(),alphaDecay:0.5});
  await layout.execute({nodes,edges});
  const link=layout.getForce('link');
  const distances=link.links().map(edge=>link.distance()(edge));
  assert.deepEqual(distances,[100,300]);
  const radii=layout.nodes().map(node=>layout.getForce('collide').radius()(node));
  assert.ok(radii[1]>radii[2]);
  const positions=[];layout.forEachNode(node=>positions.push(node));
  assert.equal(positions.length,3);
  assert.ok(positions.every(node=>Number.isFinite(node.x) && Number.isFinite(node.y)));
  assert.ok(new Set(positions.map(node=>`${node.x},${node.y}`)).size===3);
});

test('厂商统计默认前十，展开后显示全部且不改动输入', () => {
  const values=Array.from({length:12},(_,i)=>({name:String(i),count:i}));
  assert.equal(visibleVendors(values,false).length,10);
  assert.equal(visibleVendors(values,true).length,12);
  assert.equal(values.length,12);
});

test('半径采用平方根映射，标签按地区前百分之二十且保留并列',()=>{
  const graph=buildExplorationGraph([1,2,3,4,4,9].map((count,i)=>({region:'台湾',manufacturer:String(i),count})));
  const nodes=graph.nodes.filter(node=>node.kind==='manufacturer');
  assert.equal(nodes[0].size,10);
  assert.equal(nodes[5].size,36);
  assert.equal(nodes[2].size,23);
  assert.deepEqual(nodes.filter(node=>node.showLabel).map(node=>node.count),[4,4,9]);
  assert.equal(buildExplorationGraph([{region:'台湾',manufacturer:'单家',count:1}]).nodes[1].size,23);
});

test('分箱覆盖边界、地区及空箱，并按数量排列名单',()=>{
  const values=[1,2,3,5,6,10,11,20,21,50,51];
  const groups=values.map((count,i)=>({region:'美国',manufacturer:String(i),count}));
  groups.push({region:'台湾',manufacturer:'0',count:1});
  const matrix=buildVendorMatrix(groups);
  assert.deepEqual(matrix.filter(cell=>cell.region==='美国').map(cell=>cell.count),[1,1,2,2,2,2,1]);
  assert.equal(matrix.filter(cell=>cell.region==='台湾')[1].count,0);
  assert.deepEqual(matrix.find(cell=>cell.region==='美国' && cell.bin==='3–5').vendors.map(v=>v.count),[5,3]);
  assert.equal(matrix.reduce((total,cell)=>total+cell.count,0),12);
});

test('公司节点与矩阵箱按地区和公司匹配',()=>{
  const groups=[{region:'美国',manufacturer:'同名',count:1},{region:'台湾',manufacturer:'同名',count:7}];
  const cells=buildVendorMatrix(groups);
  assert.equal(findVendorCell(cells,{region:'台湾',manufacturer:'同名'}).bin,'6–10');
  assert.notEqual(vendorNodeId('台湾','同名'),vendorNodeId('美国','同名'));
  assert.equal(findVendorCell(cells,{region:'其他',manufacturer:'同名'}),null);
});
