import {test} from 'node:test';
import assert from 'node:assert/strict';
import configuration,{resolveBackendPort} from '../vite.config.js';

test('后端端口默认值和合法范围',()=>{
  assert.equal(resolveBackendPort(),8766);
  assert.equal(resolveBackendPort('9010'),9010);
  for(const value of ['0','65536','abc','1.5','  ']) assert.throws(()=>resolveBackendPort(value));
});

test('Vite 代理使用 KB_API_PORT，前端仍绑定本机5173',()=>{
  const previous=process.env.KB_API_PORT;
  try {
    process.env.KB_API_PORT='9015';
    const config=configuration({mode:'test'});
    assert.equal(config.server.proxy['/api'],'http://127.0.0.1:9015');
    assert.equal(config.server.host,'127.0.0.1');
    assert.equal(config.server.port,5173);
  } finally {
    if(previous===undefined) delete process.env.KB_API_PORT; else process.env.KB_API_PORT=previous;
  }
});
