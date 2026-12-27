; env_retrigger_course.asm — NC-1 : retrigger de la forme 4 PENDANT la course
; (demande MNS/S1b INBOX 2026-12-27-demande-stimulus-t1-t3, point 3).
; Canal A en mode enveloppe (R8=0x10), tons+bruits désactivés (R7=0x3F) :
; le mix suit dac_amp[env_vol]. EP=256 → pas à fA/(8·256) ≈ 854,5 Hz,
; course 0→31 ≈ 36 ms. Forme 4 (CONT=0, ATT=1) : course montante unique
; puis maintien à 31 (spec §6, sémantique oracle).
; Scénario : R13=4 démarre la course ; à ~24 ms (mi-course) on réécrit
; R13=4 → nouvelle course depuis 0 puis maintien à 31.
; Attendu PCM : montée, chute brutale à ~0 au retrigger, nouvelle montée,
; maintien à 255 (DAC[31]).

        org 0x8000
        di
        ld sp, 0xF000

        ld a, 7                 ; R7 = 0x3F : tons+bruits tous off
        ld e, 0x3F
        call wr_reg
        ld a, 8                 ; R8 = 0x10 : canal A mode enveloppe
        ld e, 0x10
        call wr_reg
        ld a, 11                ; R11 = 0 (EP low)
        ld e, 0
        call wr_reg
        ld a, 12                ; R12 = 1 → EP = 256
        ld e, 1
        call wr_reg
        ld a, 13                ; R13 = 4 : forme 4, démarre la course
        ld e, 4
        call wr_reg

        ld bc, 3231             ; ~24 ms (mi-course, niveau DAC ~44)
        call delay

        ld a, 13                ; retrigger PENDANT la course
        ld e, 4
        call wr_reg

        ld bc, 8077             ; ~60 ms (nouvelle course + maintien)
        call delay
        jr $

; --- wr_reg : écrit E dans le registre d'index A ---
wr_reg: ld bc, 0xFFFD
        out (c), a
        ld bc, 0xBFFD
        ld a, e
        out (c), a
        ret

; --- delay : ~26 T-states par itération de BC ---
delay:  dec bc
        ld a, b
        or c
        jr nz, delay
        ret

        end
