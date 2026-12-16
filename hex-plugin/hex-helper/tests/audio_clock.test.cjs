// SPDX-License-Identifier: AGPL-3.0-only
// Test the exact content script against small streaming WebM fixtures.
"use strict";
const vm=require("node:vm"),fs=require("node:fs"),path=require("node:path"),assert=require("node:assert/strict");
const file=fs.readFileSync(path.resolve(__dirname,"../extension/video.js"),"utf8");
const ctx={chrome:{runtime:{onMessage:{addListener(){}}}},document:{addEventListener(){}},window:{addEventListener(){}}};
vm.runInNewContext(file.replace(" api.runtime.onMessage.addListener",
  " globalThis.clock=replayClock; api.runtime.onMessage.addListener"),ctx);
const bytes=(...args)=>Buffer.from(args.flatMap(x=>typeof x==="number"?[x]:[...x]));
const tag=(id,payload)=>bytes(Buffer.from(id,"hex"),0x80+payload.length,payload);
const track=(n,codec)=>tag("ae",bytes(tag("d7",[n]),tag("86",Buffer.from(codec))));
const init=(codec="A_OPUS",muxer="Chrome",scale=[15,66,64])=>bytes(
  tag("1a45dfa3",[]),[0x18,0x53,0x80,0x67,0xff],
  tag("1549a966",bytes(tag("2ad7b1",scale),tag("4d80",Buffer.from(muxer)))),
  tag("1654ae6b",bytes(track(1,"V_VP8"),track(2,codec))));
const cluster=t=>bytes([0x1f,0x43,0xb6,0x75,0xff],tag("e7",[t>>8,t&255]));
const frame=(track,t,data,flags=0x80)=>tag("a3",bytes(0x80+track,(t>>8)&255,t&255,flags,data));
const video=(t,id)=>frame(1,t,[0x12,0x34,id]);
const audio=(t,toc=[0xfb,3])=>frame(2,t,toc);
function processBytes(input,step=input.length){
  const next=ctx.clock(),parts=[];
  for(let i=0;i<input.length;i+=step)parts.push(next(input.subarray(i,i+step)));
  parts.push(next(new Uint8Array(),true));
  return Buffer.concat(parts)
}
// Decode just the small fixture's blocks independently of the extension.
function read(out){
  const rows=[];let base=0;
  assert.ok(out.subarray(0,init().length).equals(init()));
  for(let i=init().length;i<out.length;){
    if(out[i]===0x1f){
      assert.equal(out.readUInt32BE(i),0x1f43b675);
      assert.equal(out.readUInt16BE(i+12),0xe786);
      base=out.readUIntBE(i+14,6);i+=20
    }
    assert.equal(out[i],0xa3);
    const end=i+2+(out[i+1]&127);
    rows.push([out[i+2]&127,base+out.readInt16BE(i+3),...out.subarray(i+6,end)]);
    i=end
  }
  return rows
}
const input=bytes(init(),cluster(0),audio(0),video(32,1),audio(64),video(85,2),
  cluster(127),audio(-21),video(10,3),audio(41),video(101,4));
const output=processBytes(input);
assert.deepEqual(read(output),[
  [2,0,251,3],[1,30,18,52,1],[2,60,251,3],[1,90,18,52,2],
  [2,120,251,3],[1,150,18,52,3],[2,180,251,3],[1,240,18,52,4]
]);
for(const step of [1,2,3,7,23,61,103])assert.deepEqual(processBytes(input,step),output);
// The same video timestamp can straddle audio packets and Blob boundaries.
const grouped=bytes(init(),cluster(0),audio(0),video(64,1),audio(64),video(64,2),audio(128));
assert.deepEqual(read(processBytes(grouped,1)).map(row=>row[1]),[0,60,60,61,120]);
const first=bytes(init(),cluster(0),video(0,1),video(0,2),audio(0),video(0,3),audio(60));
assert.deepEqual(read(processBytes(first,3)).map(row=>row[1]),[0,1,1,2,61]);
// Different TOC modes and frame counts. Rounding each 2.5 ms packet on
// its own would gradually move the audio away from the video.
const tocs=[[128],[128],[136],[0],[104],[16],[24],[249],[250],[251,3],[248]];
const mixed=bytes(init(),cluster(0),...tocs.map((toc,k)=>audio(k*20,toc)));
assert.deepEqual(read(processBytes(mixed,7)).map(row=>row[1]),[0,3,5,10,20,40,80,140,180,220,280]);
const long=bytes(init(),cluster(0),...Array.from({length:600},(_,k)=>audio(k*51)));
const all=read(processBytes(long,31));
assert.equal(all.length,600);
assert.ok(all.every((row,i)=>row[1]===i*60));
// A fresh playback session starts with a new clock, including after a seek.
assert.equal(read(processBytes(bytes(init(),cluster(700),audio(20))))[0][1],720);
for(const header of [init("A_VORBIS"),init("A_OPUS","Other"),init("A_OPUS","Chrome",[1])]){
  const other=bytes(header,cluster(0),audio(0),video(15,1),audio(43));
  assert.deepEqual(processBytes(other,1),other)
}
assert.throws(()=>processBytes(bytes(init(),cluster(0),audio(0,[251,0]))),/Unsupported/);
assert.throws(()=>processBytes(bytes(init(),cluster(0),audio(0,[251,7]))),/Unsupported/);
assert.throws(()=>processBytes(bytes(init(),cluster(0),frame(2,0,[248],0x82))),/Unsupported/);
assert.throws(()=>processBytes(input.subarray(0,-1)),/Unsupported/);
console.log("PASS Opus timing, fragmented WebM, video alignment, final tail, rollover and passthrough");
