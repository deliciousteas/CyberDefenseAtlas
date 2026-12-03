import {defineConfig} from 'vite';
import vue from '@vitejs/plugin-vue';

export function resolveBackendPort(value) {
  const text=value == null || value === '' ? '8766' : String(value).trim();
  if(!/^[0-9]+$/.test(text) || Number(text)<1 || Number(text)>65535) {
    throw new Error('KB_API_PORT must be an integer between 1 and 65535');
  }
  return Number(text);
}

export default defineConfig(()=>{
  const port=resolveBackendPort(process.env.KB_API_PORT);
  return {
    plugins:[vue()],
    server:{host:'127.0.0.1',port:5173,strictPort:true,proxy:{'/api':`http://127.0.0.1:${port}`}},
    build:{outDir:'dist',emptyOutDir:true}
  };
});
