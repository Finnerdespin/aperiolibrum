(function(){
    const floatActions = document.getElementById('floatActions');
    const floatTrigger = document.getElementById('floatTrigger');
    const langToggleBtn = document.getElementById('langToggleBtn');
    if (!floatActions || !floatTrigger) return;

    function setOpen(open){
        floatActions.classList.toggle('open', open);
        floatTrigger.setAttribute('aria-expanded', open ? 'true' : 'false');
    }

    floatTrigger.addEventListener('click', function(){
        setOpen(!floatActions.classList.contains('open'));
    });

    document.addEventListener('click', function(e){
        if (!floatActions.contains(e.target)){
            setOpen(false);
        }
    });

    document.addEventListener('keydown', function(e){
        if (e.key === 'Escape') setOpen(false);
    });

    if (langToggleBtn){
        langToggleBtn.addEventListener('click', async function(){
            const current = document.documentElement.getAttribute('lang') || 'nl';
            const next = current === 'nl' ? 'en' : 'nl';
            try {
                const resp = await fetch('/api/lang', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({lang: next})
                });
                if (resp.ok){
                    window.location.reload();
                }
            } catch(e){
                // ignore
            }
        });
    }
})();
