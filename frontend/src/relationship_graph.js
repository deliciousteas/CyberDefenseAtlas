import {Graph, NodeEvent, register, Circle, Line, D3ForceLayout, AutoAdaptLabel, DragCanvas, DragElement, ZoomCanvas, Tooltip} from '@antv/g6/esm/exports.js';
import {UpdateRelatedEdge, CollapseExpandNode, CollapseExpandCombo, GetEdgeActualEnds, ArrangeDrawOrder} from '@antv/g6/esm/transforms/index.js';
import {light} from '@antv/g6/esm/themes/index.js';
import {Circle as ShapeCircle, Group, Line as ShapeLine, Path, Polygon, Polyline, Rect, Text} from '@antv/g';
import {Label, Badge, Image} from '@antv/g6/esm/elements/shapes/index.js';
import {layoutRegions} from './region_layout.mjs';

for (const [category,entries] of Object.entries({
  node:{circle:Circle},edge:{line:Line},layout:{'d3-force':D3ForceLayout},theme:{light},
  behavior:{'auto-adapt-label':AutoAdaptLabel,'drag-canvas':DragCanvas,'drag-element':DragElement,'zoom-canvas':ZoomCanvas},
  plugin:{tooltip:Tooltip},
  transform:{'update-related-edges':UpdateRelatedEdge,'collapse-expand-node':CollapseExpandNode,'collapse-expand-combo':CollapseExpandCombo,'get-edge-actual-ends':GetEdgeActualEnds,'arrange-draw-order':ArrangeDrawOrder},
  shape:{circle:ShapeCircle,group:Group,line:ShapeLine,path:Path,polygon:Polygon,polyline:Polyline,rect:Rect,text:Text,label:Label,badge:Badge,image:Image},
})) for(const [name,extension] of Object.entries(entries)) register(category,name,extension);

export function createRelationshipGraph(container, relations, onSelect) {
  const positioned=layoutRegions(relations,container.clientWidth,container.clientHeight);
  const styles=getComputedStyle(document.documentElement);
  const navy=styles.getPropertyValue('--color-graph-node').trim();
  const gray=styles.getPropertyValue('--color-graph-edge').trim();
  const byId=new Map(relations.nodes.map(node=>[node.id,node]));
  const graph=new Graph({
    container, autoFit:'view', animation:false,
    data:{nodes:positioned.nodes.map(node=>({id:node.id,data:node,style:{x:node.x,y:node.y}})),
      edges:relations.edges.map((edge,index)=>({id:`edge-${index}`,source:edge.source,target:edge.target,data:edge}))},
    node:{type:'circle',style:{
      size:node=>node.data.size,zIndex:2,
      fill:node=>node.data.kind==='region' ? 'transparent' : navy,
      stroke:navy, lineWidth:1.5,
      lineDash:node=>node.data.kind==='region' ? [4,3] : [],
      labelText:node=>node.data.kind==='region' || node.data.showLabel ? node.data.label : '',
      labelPlacement:node=>node.data.kind==='region' ? 'center' : 'bottom',
      labelOffsetY:node=>node.data.kind==='region' ? 0 : 8,
      labelFill:navy,labelFontFamily:styles.fontFamily,labelFontSize:12,
      labelMaxWidth:150,labelWordWrap:true,
      increasedLineWidthForHitTesting:8,
    },state:{selected:{fill:'#ffffff',stroke:navy,lineWidth:3}}},
    edge:{style:{stroke:gray,lineWidth:0.6,opacity:0.5,zIndex:0}},
    behaviors:['zoom-canvas','drag-canvas','drag-element',
      {type:'auto-adapt-label',padding:4,sortNode:(a,b)=>{
        if(a.data.kind!==b.data.kind) return a.data.kind==='region' ? -1 : 1;
        return Math.sign((b.data.count||0)-(a.data.count||0));
      }}],
    plugins:[{type:'tooltip',getContent:async (_event,items)=>{
      const element=document.createElement('div');
      element.textContent=items[0]?.data?.label || '';
      return element;
    }}],
  });
  graph.on(NodeEvent.CLICK,event=>{const node=byId.get(event.target.id);if(node) onSelect(node);});
  return graph;
}
