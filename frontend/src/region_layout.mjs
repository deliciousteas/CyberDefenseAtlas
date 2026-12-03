import {D3ForceLayout} from '@antv/layout';
import {forceLayoutOptions} from './exploration_layout.mjs';

/** 每个地区独立模拟，使用实际包围盒摆放，避免组间力干扰。 */
export function layoutRegions(relations,width,height) {
  const nodes=[],bounds=[];
  let offset=0;
  const horizontal=width>=height;
  for(const region of [...new Set(relations.nodes.map(node=>node.region))]) {
    const group=relations.nodes.filter(node=>node.region===region);
    const center=group.find(node=>node.kind==='region');
    const vendors=group.filter(node=>node!==center);
    const input=group.map(node=>{
      const index=vendors.indexOf(node),angle=index/vendors.length*Math.PI*2;
      return {id:node.id,data:node,x:index<0?0:Math.cos(angle)*node.targetDistance,y:index<0?0:Math.sin(angle)*node.targetDistance};
    });
    const edges=relations.edges.filter(edge=>edge.source===center.id).map((edge,i)=>({id:String(i),...edge,data:edge}));
    const layout=new D3ForceLayout({...forceLayoutOptions(),clustering:false,center:false});
    // execute 初始化同步完成；手动迭代避免等待动画时钟。
    const execution=layout.execute({nodes:input,edges});
    layout.stop();layout.setFixedPosition(center.id,[0,0]);layout.tick(350);
    void execution;
    const positions=new Map();layout.forEachNode(node=>positions.set(node.id,node));
    const placed=group.map(node=>({...node,x:positions.get(node.id).x,y:positions.get(node.id).y}));
    const minX=Math.min(...placed.map(node=>node.x-node.size/2))-100;
    const maxX=Math.max(...placed.map(node=>node.x+node.size/2))+100;
    const minY=Math.min(...placed.map(node=>node.y-node.size/2))-60;
    const maxY=Math.max(...placed.map(node=>node.y+node.size/2))+60;
    const dx=horizontal?offset-minX:-((maxX+minX)/2);
    const dy=horizontal?-((maxY+minY)/2):offset-minY;
    nodes.push(...placed.map(node=>({...node,x:node.x+dx,y:node.y+dy})));
    bounds.push({region,minX:minX+dx,maxX:maxX+dx,minY:minY+dy,maxY:maxY+dy});
    offset+=(horizontal?maxX-minX:maxY-minY)+100;
    layout.destroy();
  }
  return {nodes,edges:relations.edges,bounds};
}
