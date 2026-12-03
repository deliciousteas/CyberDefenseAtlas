// 仅转换展示结构，保留后台原始来源与漏洞证据。
export function groupSources(sources) {
  const groups = new Map();
  for (const source of sources) {
    const description = (source.description || '').replace(/\s+/g, ' ').trim();
    if (!groups.has(description)) groups.set(description, {description, links: []});
    const group = groups.get(description);
    let link = group.links.find(item => item.url === source.url);
    if (!link) {link = {url:source.url, confidences:[], sources:[]}; group.links.push(link);}
    if (!link.sources.some(item => item.record_id === source.record_id)) {
      link.sources.push({record_id:source.record_id, markdown_file:source.markdown_file});
    }
    const confidence = {overall:source.confidence, name:source.product_name_confidence, description:source.product_description_confidence};
    if (!link.confidences.some(item => item.overall === confidence.overall && item.name === confidence.name && item.description === confidence.description)) link.confidences.push(confidence);
  }
  return [...groups.values()];
}

export function affectedConditions(item) {
  if(item.affected_devices) return item.affected_devices.map(entry=>entry.affected_ranges || '未提供');
  const conditions = [];
  function visit(node) {
    const matches = (node.cpeMatch || []).map(match => {
      const bounds = [['versionStartIncluding','起始版本（含）'],['versionStartExcluding','起始版本（不含）'],['versionEndIncluding','截止版本（含）'],['versionEndExcluding','截止版本（不含）']]
        .filter(([key]) => match[key]).map(([key,label]) => `${label}：${match[key]}`).join('；');
      return `${match.vulnerable === false ? '环境条件' : '受影响项'}：${match.criteria || '未提供'}${bounds ? '；'+bounds : ''}`;
    });
    const children = (node.nodes || node.children || []).map(visit).filter(Boolean);
    const entries = [...matches,...children];
    return entries.length ? `${node.negate ? '不满足 ' : ''}(${entries.join(node.operator === 'AND' ? ' 且 ' : ' 或 ')})` : '';
  }
  for (const entry of item.affected || []) {const condition=visit(entry); if(condition) conditions.push(condition);}
  return conditions.length ? conditions : ['未提供'];
}

export function vulnerabilityMetrics(item) {
  if(item.CVSS) return item.CVSS.map(entry=>({...entry,version:entry.specification}));
  return Object.values(item.metrics || {}).flatMap(entries => entries.filter(metric=>metric.cvssData).map(metric => ({
    source:metric.source || '未提供', version:metric.cvssData?.version || '未提供',
    score:metric.cvssData?.baseScore ?? '未提供', severity:metric.cvssData?.baseSeverity || metric.baseSeverity || '未提供',
    vector:metric.cvssData?.vectorString || '未提供'
  })));
}

export function weaknessDescriptions(item) {
  if(item.CWE) return item.CWE.length ? item.CWE : ['未提供'];
  const values=(item.weaknesses || []).flatMap(entry => (entry.description || []).map(text => `${text.value}${entry.source ? '（'+entry.source+'）' : ''}`));
  return values.length ? [...new Set(values)] : ['未提供'];
}

export function affectedDevices(item) {
  if(item.affected_devices) return item.affected_devices.map(entry=>({vendor:entry.vendor,device:entry.name,versions:entry.affected_ranges,status:'按官方范围记录',source:'CVE CNA affected'}));
  const cna=item.cve_record?.containers?.cna;
  if(cna?.affected?.length) return cna.affected.map(entry=>({
    vendor:entry.vendor || '未提供', device:entry.product || '未提供',
    versions:(entry.versions || []).map(version=>[
      version.version ? `版本：${version.version}` : '',
      version.lessThan ? `低于 ${version.lessThan}` : '',
      version.lessThanOrEqual ? `不高于 ${version.lessThanOrEqual}` : '',
      version.status ? `状态：${version.status}` : '',
      version.versionType ? `版本类型：${version.versionType}` : '',
      ...(version.changes || []).map(change=>`自 ${change.at} 起：${change.status}`)
    ].filter(Boolean).join('；')).join(' / ') || '未提供',
    status:entry.defaultStatus || '按版本记录', source:'CVE CNA affected'
  }));
  const entries=[];
  function visit(node) {
    for(const match of node.cpeMatch || []) {
      // CPE 中转义的冒号属于字段内容，不作为分隔符。
      const fields=[];let field='',escaped=false;
      for(const character of match.criteria || '') {
        if(escaped){field+=character;escaped=false;}
        else if(character==='\\') escaped=true;
        else if(character===':'){fields.push(field);field='';}
        else field+=character;
      }
      fields.push(field);
      const display=value=>!value || value==='*' || value==='-' ? '未指定' : value;
      const boundaries=[['versionStartIncluding','起始（含）'],['versionStartExcluding','起始（不含）'],['versionEndIncluding','截止（含）'],['versionEndExcluding','截止（不含）']].filter(([key])=>match[key]).map(([key,label])=>`${label}：${match[key]}`);
      entries.push({vendor:display(fields[3]),device:display(fields[4]),versions:[`版本：${display(fields[5])}`,...boundaries].join('；'),
        status:match.vulnerable===false?'环境条件':'受影响项',source:'NVD CPE 配置'});
    }
    for(const child of node.nodes || node.children || []) visit(child);
  }
  for(const entry of item.affected || []) visit(entry);
  return entries.filter((entry,index)=>entries.findIndex(other=>JSON.stringify(other)===JSON.stringify(entry))===index);
}
