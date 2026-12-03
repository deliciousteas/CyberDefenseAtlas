export function visibleVendors(rows, expanded) {
  return expanded ? rows.slice() : rows.slice(0, 10);
}

export const VENDOR_BINS = [
  {label:'1',max:1},{label:'2',max:2},{label:'3–5',max:5},
  {label:'6–10',max:10},{label:'11–20',max:20},
  {label:'21–50',max:50},{label:'51+',max:Infinity}
];

export const vendorNodeId=(region,manufacturer)=>JSON.stringify(['vendor',region,manufacturer]);
export function findVendorCell(cells, company) {
  return cells.find(cell=>cell.region===company?.region && cell.vendors.some(vendor=>vendor.name===company.manufacturer)) || null;
}

export function buildVendorMatrix(groups) {
  const regions=[...new Set(groups.map(group=>group.region))].sort();
  return regions.flatMap(region=>VENDOR_BINS.map((bin,index)=>{
    const previous=index ? VENDOR_BINS[index-1].max : 0;
    const vendors=groups.filter(group=>group.region===region && group.count>previous && group.count<=bin.max)
      .map(group=>({name:group.manufacturer,count:group.count}))
      .sort((a,b)=>b.count-a.count || a.name.localeCompare(b.name));
    return {region,bin:bin.label,count:vendors.length,vendors};
  }));
}

export function forceLayoutOptions() {
  return {type:'d3-force', worker:false, preventOverlap:true,
    nodeSize: node => node?.data?.size ?? node?.size ?? 48, nodeSpacing: 12,
    nodeStrength: -120, collideStrength: 1, collideIterations: 4,
    linkDistance: edge => edge?._original?.data?.targetDistance ?? edge?.data?.targetDistance ?? edge?.targetDistance ?? 200, edgeStrength: 0.7,
    clustering:true, clusterBy:node=>node?.data?.region ?? node?._original?.data?.region ?? node?.region ?? '',
    clusterFociStrength:0.3, clusterEdgeDistance:700};
}

export function buildExplorationGraph(groups) {
  const nodes=[], edges=[];
  const counts=groups.map(group=>group.count);
  const min=Math.min(...counts), max=Math.max(...counts);
  for (const region of [...new Set(groups.map(group=>group.region))]) {
    const group=groups.filter(item=>item.region===region);
    const low=Math.min(...group.map(item=>item.count)), high=Math.max(...group.map(item=>item.count));
    const ranking=group.map(item=>item.count).sort((a,b)=>b-a);
    const threshold=ranking[Math.ceil(ranking.length*0.2)-1];
    const id=JSON.stringify(['region',region]);
    nodes.push({id,label:region,kind:'region',region,size:48});
    for (const item of group) {
      const target=vendorNodeId(region,item.manufacturer);
      const targetDistance=low===high ? 200 : 300-200*(item.count-low)/(high-low);
      const size=min===max ? 23 : 2*(5+13*Math.sqrt((item.count-min)/(max-min)));
      nodes.push({id:target,label:`${item.manufacturer}（${item.count}）`,kind:'manufacturer',region,manufacturer:item.manufacturer,count:item.count,size,targetDistance,showLabel:item.count>=threshold});
      edges.push({source:id,target,label:'',targetDistance});
    }
  }
  return {nodes,edges};
}
