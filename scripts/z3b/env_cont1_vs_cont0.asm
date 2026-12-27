; env_cont1_vs_cont0.asm — NC-1 : forme 12 (CONT=1) vs forme 4 (CONT=0),
; même EP — demande MNS/S1b INBOX 2026-12-27, point 3. Vérifie que le
; patch NC-1 (formes 4-7 CONT=0) n'affecte pas les formes CONT=1.
; Canale A enveloppe, EP=256 (course ≈ 36 ms), deux phases séquentielles
; (le générateur d'enveloppe est unique et partagé → pas de deux formes
; simultanées possibles) :
;   phase 1 (~80 ms) : R13=12 (CONT=1 HOLD=0 ALT=0 ATT=1 = montée libre
;     avec wrap) → courses répétées en dents de scie ;
;   phase 2 (~80 ms) : R13=4 (CONT=0 ATT=1) → course unique puis
;     maintien à 31 (sémantique spec §6, cible du patch NC-1).
; Attendu PCM : phase 1 = dents de scie (≥ 2 wraps 255→0) ; phase 2 =
; une seule montée puis plateau à 255 sans wrap.

        org 0x8000
        di
        ld sp, 0xF000

        ld a, 7
        ld e, 0x3F
        call wr_reg
        ld a, 8
        ld e, 0x10
        call wr_reg
        ld a, 11
        ld e, 0
        call wr_reg
        ld a, 12
        ld e, 1
        call wr_reg

        ld a, 13                ; phase 1 : forme 12 (CONT=1, wrap)
        ld e, 12
        call wr_reg
        ld bc, 10769            ; ~80 ms (≥ 2 courses)
        call delay

        ld a, 13                ; phase 2 : forme 4 (CONT=0, maintien)
        ld e, 4
        call wr_reg
        ld bc, 10769            ; ~80 ms
        call delay
        jr $

wr_reg: ld bc, 0xFFFD
        out (c), a
        ld bc, 0xBFFD
        ld a, e
        out (c), a
        ret

delay:  dec bc
        ld a, b
        or c
        jr nz, delay
        ret

        end
