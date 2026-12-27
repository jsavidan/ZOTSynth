; env_retrigger_hold.asm — NC-1 : retrigger de la forme 4 APRÈS stabilisation
; (maintien à 31) — demande MNS/S1b INBOX 2026-12-27, point 3.
; Même câblage qu'env_retrigger_course (canal A enveloppe, EP=256,
; course ≈ 36 ms). Scénario : R13=4 démarre la course ; à ~50 ms la course
; est finie et le niveau tenu à 31 (255) ; on réécrit R13=4 → nouvelle
; course depuis 0 puis maintien à 31.
; Attendu PCM : montée puis plateau à 255, chute à ~0 au retrigger,
; nouvelle montée, plateau à 255.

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
        ld a, 13
        ld e, 4
        call wr_reg

        ld bc, 6731             ; ~50 ms (course finie, maintien à 31)
        call delay

        ld a, 13                ; retrigger APRÈS stabilisation
        ld e, 4
        call wr_reg

        ld bc, 8077             ; ~60 ms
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
