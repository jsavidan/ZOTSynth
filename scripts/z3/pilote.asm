; pilote.asm — prototype pilote instrument SPA-8913 (ZOTSynth Z3)
; Assemblé par scripts/z80asm.py (assembleur custom, arbitrage Jérôme 27/12/2026).
;
; Comportement :
;   1. détecte la SPA-8913 (ID $16 == $89) ;
;   2. initialise le filtre : CONFIG=LP, CUTOFF=64, RESONANCE=4, VOLUME=64 ;
;   3. émet une trame MIDI de démarrage (Note On 90 3C 40) en pollant
;      TXBUSY — preuve T8 (timing 31250, trame 10 bits) ;
;   4. boucle : drain RX (poll RXRDY $19 bit0, lecture $18 qui efface
;      RXRDY), écho immédiat de chaque octet vers TX (poll TXBUSY),
;      et sur Note On (0x90) mappe note → CUTOFF ($11) et vélocité →
;      VOLUME ($13) — prototype du mapping instrument.
;
; Protocole bus (NOTE-Z2) : select registre par $FFFD, donnée écrite par
; $BFFD, donnée LUE par $FFFD ($BFFD en lecture renvoie 0xFF, core MiST).

        org 0x8000

start:  di
        ld sp, 0xF000

; --- détection SPA-8913 : ID ($16) == $89 ---
detect: ld a, 0x16
        call rd_reg
        cp 0x89
        jr nz, detect

; --- init filtre ---
        ld a, 0x10
        ld e, 0x00
        call wr_reg               ; CONFIG = LP
        ld a, 0x11
        ld e, 64
        call wr_reg               ; CUTOFF = 64
        ld a, 0x12
        ld e, 4
        call wr_reg               ; RESONANCE = 4
        ld a, 0x13
        ld e, 64
        call wr_reg               ; VOLUME = 64

; --- trame de démarrage TX : 90 3C 40 (Note On ch1, note 60, vélocité 64) ---
        ld a, 0x90
        call tx_byte
        ld a, 0x3C
        call tx_byte
        ld a, 0x40
        call tx_byte

; --- boucle principale ---
loop:   call rx_byte              ; A = octet reçu (bloquant)
        call tx_byte              ; écho immédiat (A préservé)
        cp 0x90                   ; Note On canal 1 ?
        jr nz, loop
        call rx_byte              ; note
        call tx_byte              ; écho note
        ld e, a
        ld a, 0x11
        call wr_reg               ; CUTOFF = note (0..127)
        call rx_byte              ; vélocité
        call tx_byte              ; écho vélocité
        ld e, a
        ld a, 0x13
        call wr_reg               ; VOLUME = vélocité (gain v/64)
        jr loop

; --- rd_reg : lit le registre d'index A → A = valeur
;     select $FFFD puis IN A,(C) sur $FFFD (lecture par $FFFD)
rd_reg: ld bc, 0xFFFD
        out (c), a
        ld bc, 0xFFFD
        in a, (c)
        ret

; --- wr_reg : écrit E dans le registre d'index A
;     (en sortie A = E = valeur écrite — utilisé par tx_byte)
wr_reg: ld bc, 0xFFFD
        out (c), a
        ld bc, 0xBFFD
        ld a, e
        out (c), a
        ret

; --- tx_byte : émet l'octet A vers MDATA ($18) en pollant TXBUSY ($19 bit1)
;     A préservé en sortie.
tx_byte: push af
tx_wait: ld a, 0x19
        call rd_reg
        and 0x02                  ; TXBUSY ?
        jr nz, tx_wait
        pop af
        ld e, a
        ld a, 0x18
        call wr_reg
        ret

; --- rx_byte : attend RXRDY ($19 bit0) puis lit MDATA ($18) → A = octet
;     (la lecture de $18 efface RXRDY, spec §3bis)
rx_byte: ld a, 0x19
        call rd_reg
        and 0x01                  ; RXRDY ?
        jr z, rx_byte
        ld a, 0x18
        call rd_reg
        ret

        end
