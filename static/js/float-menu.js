(function(){
    const floatActions = document.getElementById('floatActions');
    const floatTrigger = document.getElementById('floatTrigger');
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

})();
