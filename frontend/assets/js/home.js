(() => {
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  document.querySelectorAll('.faq-list details').forEach(details => {
    const summary=details.querySelector('summary'), body=details.querySelector('p');
    let animation;
    summary.addEventListener('click',e=>{
      if(reduce || !body.animate)return;
      e.preventDefault();animation?.cancel();
      if(!details.open){details.open=true;animation=body.animate([{opacity:0,transform:'translateY(-5px)'},{opacity:1,transform:'none'}],{duration:180,easing:'ease-out'});}
      else {animation=body.animate([{opacity:1},{opacity:0}],{duration:150});animation.onfinish=()=>{details.open=false;};}
    });
  });
  document.querySelectorAll('.product-feature figure a').forEach(link=>{
    link.addEventListener('click',e=>{
      if(e.ctrlKey||e.metaKey||e.shiftKey)return;
      e.preventDefault();const dialog=document.createElement('dialog');dialog.className='product-lightbox';
      const close=document.createElement('button');close.type='button';close.className='lightbox-close';close.textContent='×';close.setAttribute('aria-label',document.documentElement.lang==='ar'?'إغلاق':'Fermer');
      const img=document.createElement('img');img.src=link.href;img.alt=link.querySelector('img').alt;
      dialog.append(close,img);document.body.append(dialog);dialog.showModal();
      const dismiss=()=>dialog.close();close.onclick=dismiss;dialog.onclick=ev=>{if(ev.target===dialog)dismiss();};
      dialog.addEventListener('close',()=>{dialog.remove();link.focus();});
    });
  });
})();
