"""검수 뷰어 — T-101 표의 신발 형태로 그리는 공통 단품·착장 SVG 조각."""

# 그림의 유형만 정의한다. 추천/색/궁합 판정과 아이템 이름 목록은 이곳에 두지 않는다.
SCRIPT = r'''
// T-101: 표의 형태를 그림 유형으로 바꾸고 모르는 값은 기존 분류로 돌린다.
function shoeKind(form){return ({"첼시":"chelsea","레이스업 워커":"worker","기본 지퍼형":"ankle","발레 플랫":"ballet","메리제인":"mary","펌프스":"pump","뮬":"mule","슬링백":"sling","낮은 굽 뒤 스트랩":"strapsandal","코트형":"court","독일군형":"german","로우 프로파일":"lowprofile"})[form]||null;}
// T-101: 유형·색을 받아 공통 SVG를 만들며 단품과 착장에서 같은 조각을 쓴다.
function detailedShoes(k,c){
 if(!["chelsea","worker","ankle","ballet","mary","pump","mule","sling","strapsandal","court","german","lowprofile"].includes(k))return null;
 const s=st(c),S=(d,f=c,t=s)=>P(d,f,t),line=(d,t=s,w=1.4)=>L(d,t,w);
 const one=x=>{let g="";
 // T-108: 같은 추천 색 안에서 밑창 두께/앞코/오버레이로 세 형태를 구분한다.
 if(["court","german","lowprofile"].includes(k)){
  if(k==="court"){
   g+=S(`M${x+1} 400 L${x+9} 398 L${x+17} 403 L${x+28} 403 Q${x+36} 404 ${x+37} 412 L${x+35} 416 L${x} 416 Z`);
   g+=S(`M${x} 412 Q${x+21} 415 ${x+37} 412 L${x+37} 420 L${x} 420 Z`,shade(c,.8));
   g+=line(`M${x+4} 402 L${x+8} 409 M${x+16} 404 L${x+12} 411 M${x+21} 404 L${x+18} 411`);
   g+=line(`M${x+26} 405 Q${x+20} 408 ${x+25} 412`,s,.9);
  }else if(k==="german"){
   g+=S(`M${x+1} 402 L${x+8} 400 L${x+16} 406 Q${x+36} 403 ${x+38} 414 L${x+34} 418 L${x} 418 Z`);
   g+=S(`M${x} 415 L${x+38} 414 L${x+37} 419 L${x} 419 Z`,shade(c,.8));
   g+=S(`M${x+24} 407 Q${x+21} 410 ${x+25} 414 L${x+37} 414 Q${x+35} 406 ${x+24} 407 Z`,shade(c,.7));
   g+=S(`M${x+17} 405 L${x+22} 406 L${x+26} 414 L${x+21} 414 Z`,shade(c,.7));
   g+=line(`M${x+7} 403 L${x+13} 412 M${x+13} 405 L${x+9} 408 M${x+17} 407 L${x+13} 410`);
  }else{
   g+=S(`M${x} 405 L${x+8} 403 Q${x+16} 410 ${x+27} 409 Q${x+36} 408 ${x+40} 415 L${x+34} 418 L${x} 418 Z`);
   g+=S(`M${x} 416 L${x+40} 415 L${x+38} 419 L${x} 419 Z`,shade(c,.8));
   g+=line(`M${x+8} 405 L${x+15} 413 M${x+16} 409 L${x+12} 411 M${x+21} 410 L${x+17} 413`);
   g+=line(`M${x+27} 411 Q${x+30} 412 ${x+32} 415`,s,.9);
  }
  return g;
 }
 if(["chelsea","worker","ankle"].includes(k)){
  const top=k==="worker"?376:381;
  g+=S(`M${x+3} ${top} L${x+25} ${top} L${x+25} 401 Q${x+33} 403 ${x+36} 412 L${x+34} 417 L${x} 417 L${x} 402 Z`);
  if(k==="chelsea")g+=S(`M${x+10} 383 L${x+21} 383 L${x+20} 400 L${x+12} 401 Z`,shade(c,.65));
  if(k==="worker"){
   g+=line(`M${x+10} 379 L${x+20} 401 M${x+20} 379 L${x+10} 401`);
   for(let y=382;y<401;y+=5)g+=line(`M${x+10} ${y} L${x+20} ${y}`,s,1.8);
   for(let a=1;a<32;a+=7)g+=S(`M${x+a} 416 L${x+a+4} 416 L${x+a+4} 420 L${x+a} 420 Z`);
  }else if(k==="ankle"){
   g+=line(`M${x+6} 383 L${x+6} 401`);
   g+=S(`M${x} 415 L${x+9} 415 L${x+8} 422 L${x+1} 422 Z`);
  }else g+=line(`M${x+1} 416 L${x+34} 416`,s,2);
  return g;
 }
 if(k==="ballet"||k==="mary"){
  g+=S(`M${x+1} 403 Q${x+5} 399 ${x+8} 400 Q${x+7} 411 ${x+19} 411 Q${x+29} 411 ${x+26} 404 Q${x+35} 407 ${x+35} 414 Q${x+30} 420 ${x+4} 418 Q${x-1} 416 ${x+1} 403 Z`);
  if(k==="mary")g+=S(`M${x+3} 401 L${x+27} 404 L${x+27} 408 L${x+3} 405 Z`);
  return g;
 }
 if(k==="strapsandal"){
  g+=S(`M${x-1} 414 Q${x+17} 410 ${x+36} 414 L${x+35} 419 L${x-1} 419 Z`);
  g+=S(`M${x+2} 399 L${x+7} 397 L${x+29} 412 L${x+23} 415 Z`);
  g+=S(`M${x+28} 399 L${x+33} 402 L${x+10} 415 L${x+4} 412 Z`);
  g+=S(`M${x+3} 398 Q${x-1} 388 ${x+18} 389 L${x+26} 394 L${x+24} 397 L${x+17} 392 Q${x+4} 392 ${x+6} 398 Z`);
  return g;
 }
 g+=S(`M${x+2} 414 L${x+9} 414 L${x+8} 422 L${x+2} 422 Z`);
 if(k==="mule"||k==="sling"){
  g+=S(`M${x+15} 403 Q${x+27} 403 ${x+37} 416 L${x+12} 418 L${x+6} 414 Q${x+14} 415 ${x+15} 403 Z`);
  if(k==="sling")g+=S(`M${x+2} 402 Q${x} 392 ${x+14} 394 L${x+25} 402 L${x+23} 405 L${x+13} 397 Q${x+4} 396 ${x+5} 402 Z`);
 }else g+=S(`M${x+1} 402 L${x+7} 400 Q${x+8} 411 ${x+20} 411 L${x+24} 404 L${x+38} 416 Q${x+26} 420 ${x+3} 417 Z`);
 return g;
 };
 return one(56)+one(104);
}
'''
