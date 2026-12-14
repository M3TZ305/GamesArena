(() => {
    const game = document.querySelector("#id_game");
    const mode = document.querySelector("#id_game_mode");
    if (!game || !mode) return;
    function update() {
        for (const option of document.querySelectorAll("option[data-game]")) {
            const hide = option.dataset.game !== game.value;
            option.hidden = option.disabled = hide;
            if (hide) option.selected = false;
        }
        if (!mode.value && game.value) {
            const standard = mode.querySelector('option[data-default="1"]:not(:disabled)');
            if (standard) mode.value = standard.value;
        }
        mode.disabled = game.disabled || !game.value;
        mode.options[0].hidden = Boolean(mode.value);
    }
    game.addEventListener("change", update);
    update();
})();
