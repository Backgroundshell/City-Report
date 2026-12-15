/* Commit a same-origin document before using the Strict session cookie. */
(() => {
    const target=document.querySelector('#oauth-continue')?.getAttribute('href');
    if(target!=='/' && target!=='/#/settings')return;
    history.replaceState(null,'','/login');
    location.replace(target);
})();
