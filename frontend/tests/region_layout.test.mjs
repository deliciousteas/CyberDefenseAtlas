import {test} from 'node:test';
import assert from 'node:assert/strict';
import {layoutRegions} from '../src/region_layout.mjs';
import {buildExplorationGraph} from '../src/exploration_layout.mjs';
test('独立布局保留节点，地区包围盒不重叠',()=>{
  const groups=['美国','台湾'].flatMap(region=>Array.from({length:15},(_,i)=>({region,manufacturer:String(i),count:i+1})));
  const result=layoutRegions(buildExplorationGraph(groups),1000,560);
  assert.equal(result.nodes.length,32);
  assert.ok(result.nodes.every(n=>Number.isFinite(n.x)&&Number.isFinite(n.y)));
  const left=result.bounds[0],right=result.bounds[1];
  assert.ok(left.maxX<right.minX);
  assert.equal(layoutRegions({nodes:[],edges:[]},100,100).nodes.length,0);
});
