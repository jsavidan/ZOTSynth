; phantasie3_test.asm — Z13 E3 : harnais de test de la bascule filtre.
; CONCATENÉ à la suite du player (même org, code contigu — l'assembleur
; ne remplit pas les gaps d'org) par tools/phantasie/verify_player.py,
; qui recalcule MUS_ADDR en point fixe sur l'ensemble player+harnais.
; Le .mus est ensuite appended après le harnais dans le binaire de test.
;
; Scénario : init_all (détection ID + reset), puis deux bascules
; simulées via toggle_request (la lecture clavier réelle n'est pas
; injectable sous aydump — c'est apply_toggle qui est testée
; directement).

harness:
        di
        ld sp,$F000
        call init_all           ; détecte SPA + reset (écrit bloc d'init)
        ld a,1
        ld (toggle_request),a
        call apply_toggle       ; bascule 1 : filtre ON (si SPA détectée)
        ld a,1
        ld (toggle_request),a
        call apply_toggle       ; bascule 2 : retour défauts reset
hloop:  jr hloop

        end
