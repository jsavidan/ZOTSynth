; pilote_v2.asm — pilote instrument SPA-8913 v2 (ZOTSynth Z5)
; Architecture arbitrée par Jérôme (27/12/2026) : hybride
;   - boucle serrée = TRANSPORT + application bus (temps critique) :
;     poll $19 → drain RX vers RXFIFO RAM (64 o), écho TX depuis
;     TXFIFO RAM dès TXBUSY=0, application des mappings en attente
;     (CMDFIFO) — SEULE utilisatrice du bus AY/UART. Itération pire
;     cas < 1 120 cycles (budget spec T9b, ADR-T9).
;   - ISR frame 50 Hz (IM 2, vecteur RAM 0xF0FF, EI) = INSTRUMENT :
;     consomme la RXFIFO, parse le flux MIDI (running status), décider
;     le mapping Note On/Off → pousse les commandes (reg,val) dans la
;     CMDFIFO RAM. NE TOUCHE PLUS AU BUS (amendement Z5, voir NOTE-Z5
;     §3 amendé : hazard de latch mesuré + interruptions frame perdues
;     par fenêtres DI — la séparation bus boucle / décision ISR est
;     portée par la CMDFIFO, pattern SPSC à writer unique).
; Contrat FIFO et invariants : resultats/z5/NOTE-Z5.md §3 (définis
; AVANT le code, amendés après mesures — voir §3 bis de la NOTE) :
;   F1 writer unique par index (8 bits atomiques) ; F2 producteurs :
;   RXFIFO→boucle, TXFIFO→boucle, CMDFIFO→ISR ; F3 vide head==tail,
;   plein (head+1)&0x3F==tail, jamais d'écrasement (ovf_cnt) ;
;   F4 preemption SPSC sûre ; B1 AMENDÉ : plus aucune fenêtre DI —
;   la boucle est le seul utilisateur du bus (l'ISR n'y touche pas),
;   les FIFO sont SPSC à index 8 bits writer unique → iff1=1 permanent
;   après l'EI d'init → toutes les interruptions frame acceptées.
; Assemblé par scripts/z80asm.py (extensions Z5 : im, ld i,a, reti,
; ld (nn),hl, ld hl,(nn), JR forward, garde anti-collision).
;
; Protocole bus (NOTE-Z2) : select registre par $FFFD, donnée écrite
; par $BFFD, donnée LUE par $FFFD ($BFFD en lecture = 0xFF).

; ---- carte RAM (NOTE-Z5 §3 amendé 27/12) ----
rx_head       equ 0xF140      ; index écriture RXFIFO (boucle seule)
rx_tail       equ 0xF141      ; index lecture RXFIFO (ISR seule)
push_cnt      equ 0xF142      ; 16 bits — poussées RXFIFO (preuve)
pop_cnt       equ 0xF144      ; 16 bits — consommations ISR (preuve)
rx_ovf        equ 0xF146      ; dépassements RXFIFO (doit rester 0)
tx_head       equ 0xF147      ; index écriture TXFIFO (boucle seule)
tx_tail       equ 0xF148      ; index lecture TXFIFO (boucle seule)
tx_ovf        equ 0xF149      ; échos perdus si TXFIFO pleine
isr_cnt       equ 0xF14A      ; 16 bits — entrées ISR (preuve)
parse_status  equ 0xF14C      ; running status courant (0 = aucun)
parse_rem     equ 0xF14D      ; data bytes restants du message
parse_d1      equ 0xF14E      ; 1er data byte du message (note)
mp_vel        equ 0xF14F      ; scratch ISR : vélocité sauvée
cmd_head      equ 0xF480      ; index écriture CMDFIFO (ISR seule)
cmd_tail      equ 0xF481      ; index lecture CMDFIFO (boucle seule)
cmd_ovf       equ 0xF482      ; commandes perdues si CMDFIFO pleine
rx_data       equ 0xF200      ; RXFIFO données (64 octets, page 0xF2)
tx_data       equ 0xF300      ; TXFIFO données (64 octets, page 0xF3)
cmd_data      equ 0xF400      ; CMDFIFO (64 entrées × 2 o : reg,val)

        org 0x8000

start:  di
        ld sp,0xF000

; --- détection SPA-8913 : ID ($16) == $89 ---
detect: ld a,0x16
        call rd_reg
        cp 0x89
        jr nz,detect

; --- init filtre ---
        ld a,0x10
        ld e,0x00
        call wr_reg               ; CONFIG = LP
        ld a,0x11
        ld e,64
        call wr_reg               ; CUTOFF = 64
        ld a,0x12
        ld e,4
        call wr_reg               ; RESONANCE = 4
        ld a,0x13
        ld e,64
        call wr_reg               ; VOLUME = 64

; --- init FIFO + compteurs + parseur ---
        xor a
        ld (rx_head),a
        ld (rx_tail),a
        ld (tx_head),a
        ld (tx_tail),a
        ld (cmd_head),a
        ld (cmd_tail),a
        ld (rx_ovf),a
        ld (tx_ovf),a
        ld (cmd_ovf),a
        ld (parse_status),a
        ld (parse_rem),a
        ld hl,0
        ld (push_cnt),hl
        ld (pop_cnt),hl
        ld (isr_cnt),hl

; --- IM 2 : I=0xF0, vecteur en 0xF0FF (data bus 0xFF à l'acquittement) ---
        ld a,0xF0
        ld i,a
        ld hl,isr
        ld (0xF0FF),hl
        im 2

; --- trame de démarrage dans TXFIFO (90 3C 40) ---
        ld e,0x90
        call tx_push
        ld e,0x3C
        call tx_push
        ld e,0x40
        call tx_push

; --- boucle serrée. bc = 0xFFFD maintenu (wr_reg le restaure).
;     AUCUNE fenêtre DI : la boucle est le seul utilisateur du bus,
;     les FIFO sont SPSC à writer unique → iff1=1 permanent (B1 amendé).
        ld bc,0xFFFD
        ei
loop:   call poll_status          ; A = $19
        and 0x01                  ; RXRDY ?
        jr z,loop_tx
        call rx_drain             ; lit $18 → RXFIFO + écho TXFIFO
loop_tx: call poll_status         ; A = $19 frais
        and 0x02                  ; TXBUSY ?
        jr nz,loop_cmd
        call tx_try_pop           ; si TXFIFO non vide : écrit $18
loop_cmd: call cmd_apply          ; applique 1 mapping en attente (CMDFIFO)
        jr loop

; ==== primitives bus de la boucle (SEUL utilisateur du bus, B1 amendé :
; plus de di/ei — atomicité par mono-thread). bc = 0xFFFD requis.
; Clobber a,f.

poll_status:                      ; → A = MSTATUS ($19)
        ld a,0x19
        out (c),a                 ; select MSTATUS
        in a,(c)                  ; lecture par $FFFD
        ret

rx_read:                          ; → A = MDATA ($18), efface RXRDY
        ld a,0x18
        out (c),a
        in a,(c)
        ret

; ==== transport RX : lit $18, pousse RXFIFO + écho TXFIFO ====
; Clobber a,d,e,hl,f. bc préservé.
rx_drain:
        call rx_read              ; A = octet
        ld e,a                    ; E = octet (convention push)
        call rx_push              ; E → RXFIFO (préserve e)
        call tx_push              ; E → TXFIFO (écho, préserve e)
        ret

; ==== rx_push : E = octet → RXFIFO. Producteur = boucle (F1/F2). ====
; Plein ssi (head+1)&0x3F == tail (F3) → ovf_cnt++, octet jeté
; (jamais d'écrasement). Clobber a,d,hl,f. Préserve e,bc.
rx_push:
        ld a,(rx_head)
        inc a
        and 0x3F                  ; next = (head+1) mod 64
        ld d,a                    ; D = next
        ld a,(rx_tail)            ; tail (écrit ISR, 8 bits atomique)
        cp d
        jr z,rx_push_ovf          ; next == tail → plein
        ld a,(rx_head)
        ld h,0xF2                 ; HL = rx_data + head (head < 64)
        ld l,a
        ld a,e                    ; récupère l'octet
        ld (hl),a                 ; store donnée
        ld a,d
        ld (rx_head),a            ; head = next
        ld hl,(push_cnt)          ; push_cnt++ (16 bits)
        inc hl
        ld (push_cnt),hl
        ret
rx_push_ovf:
        ld a,(rx_ovf)
        inc a
        ld (rx_ovf),a
        ret

; ==== tx_push : E = octet → TXFIFO (écho). Boucle seule (F2). ====
; Clobber a,d,hl,f. Préserve e,bc.
tx_push:
        ld a,(tx_head)
        inc a
        and 0x3F
        ld d,a
        ld a,(tx_tail)
        cp d
        jr z,tx_push_ovf
        ld a,(tx_head)
        ld h,0xF3                 ; HL = tx_data + head
        ld l,a
        ld a,e
        ld (hl),a
        ld a,d
        ld (tx_head),a
        ret
tx_push_ovf:
        ld a,(tx_ovf)
        inc a
        ld (tx_ovf),a
        ret

; ==== tx_try_pop : si TXFIFO non vide, pop et écrit $18 (démarre TX) ====
; Clobber a,d,e,hl,f. bc restauré à 0xFFFD.
tx_try_pop:
        ld a,(tx_head)
        ld d,a
        ld a,(tx_tail)
        cp d                      ; vide ssi head == tail (F3)
        jr z,tx_empty
        ld h,0xF3                 ; HL = tx_data + tail
        ld l,a
        ld a,(hl)                 ; A = octet à émettre
        ld e,a                    ; sauver octet
        ld a,(tx_tail)
        inc a
        and 0x3F
        ld (tx_tail),a            ; tail = (tail+1) mod 64
        ld a,e                    ; récupère l'octet
        push af                   ; sauver octet (A requis pour select)
        ld a,0x18
        out (c),a                 ; select MDATA (bc=0xFFFD)
        ld bc,0xBFFD
        pop af
        out (c),a                 ; écrire donnée → TX démarre
        ld bc,0xFFFD              ; restaurer bc
tx_empty:
        ret

; ==== cmd_apply : applique UNE commande en attente de la CMDFIFO ====
; (mapping décidé par l'ISR). Producteur = ISR, consommateur = boucle
; (F1/F2, SPSC). La boucle est le seul utilisateur du bus → wr_reg
; atomique par mono-thread, sans DI. Clobber a,d,e,hl,f.
cmd_apply:
        ld a,(cmd_head)
        ld d,a                    ; D = head
        ld a,(cmd_tail)
        cp d
        jr z,cmd_none             ; vide ssi head == tail (F3)
        add a,a                   ; A = 2*tail (< 128, pas de carry)
        ld h,0xF4                 ; HL = &cmd_data[tail] (reg à +0)
        ld l,a
        ld a,(hl)                 ; A = reg
        inc hl
        ld e,(hl)                 ; E = val
        ld d,a                    ; D = reg (le temps de maj tail)
        ld a,(cmd_tail)
        inc a
        and 0x3F
        ld (cmd_tail),a           ; tail = (tail+1) mod 64
        ld a,d                    ; A = reg
        call wr_reg               ; applique (reg,val) — bc restauré
cmd_none:
        ret

; ==== ISR frame 50 Hz (IM 2, vecteur 0xF0FF). Instrument uniquement. ====
; NE TOUCHE PAS AU BUS (B1 amendé) : décide les mappings et les pousse
; dans la CMDFIFO. IFF1=0 à l'entrée ; ei obligatoire avant reti
; (IFF2=0 à l'acceptation, RETI copie IFF2→IFF1).
isr:    push af
        push bc
        push de
        push hl
        ld hl,(isr_cnt)           ; isr_cnt++ (preuve memdump)
        inc hl
        ld (isr_cnt),hl
isr_loop:
        ld a,(rx_head)            ; head (écrit boucle)
        ld d,a
        ld a,(rx_tail)
        cp d
        jr z,isr_done             ; FIFO vide → fin
        ld h,0xF2                 ; HL = rx_data + tail
        ld l,a
        ld a,(hl)                 ; A = octet
        ld e,a                    ; sauver octet
        ld a,(rx_tail)
        inc a
        and 0x3F
        ld (rx_tail),a            ; tail = (tail+1) mod 64
        ld hl,(pop_cnt)           ; pop_cnt++
        inc hl
        ld (pop_cnt),hl
        ld a,e                    ; récupère l'octet
        call midi_parse
        jr isr_loop
isr_done:
        pop hl
        pop de
        pop bc
        pop af
        ei
        reti

; ==== midi_parse : A = octet du flux RX. Machine à états running status. ====
; État en RAM : parse_status / parse_rem / parse_d1 (persiste entre frames).
; Clobber a,d,e,hl,f + bc via cmd_push (sauvegardés par l'ISR).
midi_parse:
        cp 0x80
        jr c,mp_data              ; < 0x80 → data byte
        ; --- status byte ---
        ld (parse_status),a       ; running status = ce status
        cp 0xF0
        jr z,mp_sys               ; system : pas de running status (simplifié)
        call mp_setlen            ; A = status → A = nb data bytes
        ld (parse_rem),a
        ret
mp_sys:
        xor a
        ld (parse_status),a
        ld (parse_rem),a
        ret
mp_data:                          ; A = data byte (< 0x80)
        ld d,a                    ; D = data byte courant
        ld a,(parse_rem)
        or a
        jr nz,mp_indata           ; message en cours → continuer
        ld a,(parse_status)
        or a
        jr z,mp_ignore            ; aucun status mémorisé → ignorer
        call mp_setlen            ; running status → nouveau message
        ld (parse_rem),a
mp_indata:
        ld a,(parse_rem)
        dec a
        ld (parse_rem),a
        jr z,mp_last              ; dernier data byte → traiter le message
        ld a,d                    ; premier data byte → sauver (note)
        ld (parse_d1),a
        ret
mp_last:                          ; message complet, D = dernier data byte
        ld a,(parse_status)
        cp 0x90                   ; Note On ch1 ?
        jr z,mp_noteon
        cp 0x80                   ; Note Off ch1 ?
        jr z,mp_noteoff
        ret                       ; autre message → ignoré (parsé)
mp_noteon:                        ; parse_d1 = note, D = vélocité
        ld a,d
        ld (mp_vel),a             ; sauver vélocité (D requis pour cmd_push)
        ld a,(parse_d1)
        ld e,a                    ; E = note (valeur)
        ld d,0x11                 ; D = registre CUTOFF
        call cmd_push             ; pousse (CUTOFF, note)
        ld a,(mp_vel)
        ld e,a                    ; E = vélocité
        ld d,0x13                 ; D = registre VOLUME
        call cmd_push             ; pousse (VOLUME, vélocité)
        ret
mp_noteoff:
        ld e,0                    ; E = 0
        ld d,0x13                 ; D = registre VOLUME
        call cmd_push             ; pousse (VOLUME, 0)
        ret
mp_ignore:
        ret

; mp_setlen : A = status → A = nb data bytes (0/1/2). Clobber a,e,f.
mp_setlen:
        ld e,a
        and 0xF0
        cp 0xC0                   ; Program Change : 1 data
        jr z,msl_1
        cp 0xD0                   ; Channel Pressure : 1 data
        jr z,msl_1
        cp 0xF0                   ; System : 0 data
        jr z,msl_0
        ld a,2                    ; 0x80-0xB0, 0xE0 : 2 data
        ret
msl_1:
        ld a,1
        ret
msl_0:
        xor a
        ret

; ==== cmd_push : D = registre, E = valeur → CMDFIFO. Producteur = ISR. ====
; Plein ssi (head+1)&0x3F == tail (F3) → cmd_ovf++, commande jetée.
; Clobber a,b,hl,f. Préserve d,e. Appelé uniquement en contexte ISR
; (bc sauvegardé par l'ISR).
cmd_push:
        ld a,(cmd_head)
        inc a
        and 0x3F                  ; next = (head+1) mod 64
        ld b,a                    ; B = next
        ld a,(cmd_tail)           ; tail (écrit boucle, 8 bits atomique)
        cp b
        jr z,cmd_push_ovf         ; next == tail → plein
        ld a,(cmd_head)
        add a,a                   ; A = 2*head (< 128)
        ld h,0xF4                 ; HL = &cmd_data[head]
        ld l,a
        ld a,d                    ; reg
        ld (hl),a                 ; store reg à +0
        inc hl
        ld a,e                    ; val
        ld (hl),a                 ; store val à +1
        ld a,b
        ld (cmd_head),a           ; head = next
        ret
cmd_push_ovf:
        ld a,(cmd_ovf)
        inc a
        ld (cmd_ovf),a
        ret

; ==== routines bus — utilisées par l'init (DI, mono-thread) et par la
; boucle pour loop_cmd (mono-thread) : atomiques dans les deux cas.
; L'ISR ne les appelle PLUS (B1 amendé). Pas de réentrance : un seul
; thread les appelle à la fois (init avant EI, ou boucle, ou jamais
; l'ISR). ====

; rd_reg : A = index registre → A = valeur (lecture par $FFFD)
rd_reg: ld bc,0xFFFD
        out (c),a
        ld bc,0xFFFD
        in a,(c)
        ret

; wr_reg : A = index registre, E = valeur. Restaure bc = 0xFFFD en
; sortie (convention de la boucle).
wr_reg: ld bc,0xFFFD
        out (c),a
        ld bc,0xBFFD
        ld a,e
        out (c),a
        ld bc,0xFFFD
        ret

        end
