import {analyze} from './analysis.js';

importScripts('../katex/katex.min.js');
self.onmessage = ({data:{id,text,mode}}) => {
  try {
    self.postMessage({id,...analyze(text,mode,self.katex)});
  } catch {
    self.postMessage({id,failed:true});
  }
};
