// From the repository root after fetching origin/updates.
const {execFileSync}=require('node:child_process');
const crypto=require('node:crypto'),assert=require('node:assert/strict'),fs=require('node:fs');
const read=path=>execFileSync('git',['show',path],{maxBuffer:16e6});
const hashes={};
for(const version of ['28','29']){
 const current=version==='29';
 const source=current?'142c1595c21ea7e0e35547367f9cc13e713f3b71':'9ecc708799faa69ad4e4f0130c7c8a9834035e48';
 const patch=read(source+':nintendont/start-menu.patch').toString();
 const point=Buffer.from(patch.match(/#define GH_KEY .+/)[0].match(/0x../g).map(Number));
 const key=crypto.createPublicKey({format:'jwk',key:{kty:'EC',crv:'P-256',x:point.subarray(1,33).toString('base64url'),y:point.subarray(33).toString('base64url')}});
 const [data,sig]=read('74f4557f577e2e3ca242d068386692f4bb5203b6:'+(current?'afterglow-v2.txt':'afterglow.txt')).toString().split('sign ');
 assert(crypto.verify('sha256',Buffer.from(data),key,Buffer.from(sig,'base64')));
 assert(data.startsWith('AFTERGLOW 1\nupdate '+version+'\n'));
 hashes[version]={};
 let count=0;
 fs.mkdirSync(__dirname+'/'+version,{recursive:true});
 for(let [,size,sha,file] of data.matchAll(/^file (\d+) (\w+) ([\w.-]+) /gm)){
  let b=read('origin/updates:'+version+'/'+file);
  assert.equal(+size,b.length);
  assert.equal(sha,crypto.createHash('sha256').update(b).digest('hex'));
  count++;
  if(!['start-menu.dol','nes.core','gba.core','n64.core','snes.core'].includes(file))continue;
  if(file==='start-menu.dol'){
   assert(b.includes(point)&&b.includes('AFTERGLOW_UPDATE='+version+';'));
   if(current)assert(b.includes('afterglow-v2.txt'));
  }
  hashes[version][file]=sha;
  fs.writeFileSync(__dirname+'/'+version+'/'+file,b);
 }
 assert.equal(count,7);
 assert.equal(Object.keys(hashes[version]).length,5);
 console.log('Verified update',version,'signature and all files.');
}
fs.writeFileSync(__dirname+'/verified.json',JSON.stringify(hashes,null,2));
