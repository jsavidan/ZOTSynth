; pilote_v4.asm — pilote instrument v4 (ZOTSynth Z8, priorité cmd > TX)
; Basé sur scripts/z6/pilote_v3.asm (durci, NOTE-Z6).
; Changement unique (NOTE-Z8 §2, orientation Jérôme 27/12 actée :
; « priorité cmd > TX en backlog CMDFIFO acceptable pour un
; instrument », vert S1b 18:45) : sur le chemin TXBUSY=0, un test de
; backlog CMDFIFO est inséré APRES le service RX (RX reste
; prioritaire) et AVANT tx_try_pop :
;   - backlog vide    → service TX inchangé (v3) ;
;   - backlog non vide → commandes prioritaires selon la garde
;     (1 en charge si RXRDY, jusqu'à 4 en idle), TX DIFFÉRÉ (pas de
;     nouvelle émission tant que le backlog persiste ; l'émission
;     matérielle en cours continue — chemin TXBUSY=1 inchangé).
; Coût ajouté : ~41 cycles sur le seul chemin « TXBUSY=0 sans
; backlog » (cible interne Z8 : charge ≤ 850, spec ≤ 1120 —
; dérivation NOTE-Z8 §2).
; Invariants INCHANGÉS (NOTE-Z5 §3 amendé, validé Jérôme) : la boucle
; est la SEULE utilisatrice du bus (l'ISR ne touche pas au bus, elle
; empile dans la CMDFIFO) ; FIFO SPSC à index 8 bits writer unique ;
; zéro fenêtre DI ; ei obligatoire avant reti ; RX prioritaire.
; D reste correct : « ld a,d » (tx_served) n'est atteignable que via
; loop_tx_service.
;
; Protocole bus (NOTE-Z2) : select registre par $FFFD, donnée écrite
; par $BFFD, donnée LUE par $FFFD.

; ---- carte RAM (identique v2 + last_status) ----
rx_head       equ 0xF140
rx_tail       equ 0xF141
push_cnt      equ 0xF142      ; 16 bits — poussées RXFIFO (preuve)
pop_cnt       equ 0xF144      ; 16 bits — consommations ISR (preuve)
rx_ovf        equ 0xF146
tx_head       equ 0xF147
tx_tail       equ 0xF148
tx_ovf        equ 0xF149
isr_cnt       equ 0xF14A      ; 16 bits
parse_status  equ 0xF14C
parse_rem     equ 0xF14D
parse_d1      equ 0xF14E
mp_vel        equ 0xF14F
cmd_head      equ 0xF480
cmd_tail      equ 0xF481
cmd_ovf       equ 0xF482
last_status   equ 0xF483      ; status pollé de l'itération (G1)
rx_data       equ 0xF200      ; RXFIFO 64 o (page 0xF2)
tx_data       equ 0xF300      ; TXFIFO 64 o (page 0xF3)
cmd_data      equ 0xF400      ; CMDFIFO 64 entrées × 2 o (reg,val)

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
        ld (tx_tail),a
        ld (cmd_head),a
        ld (cmd_tail),a
        ld (rx_ovf),a
        ld (tx_ovf),a
        ld (cmd_ovf),a
        ld (parse_status),a
        ld (parse_rem),a
        ld (last_status),a
        ld hl,0
        ld (push_cnt),hl
        ld (pop_cnt),hl
        ld (isr_cnt),hl

; --- IM 2 : I=0xF0, vecteur en 0xF0FF ---
        ld a,0xF0
        ld i,a
        ld hl,isr
        ld (0xF0FF),hl
        im 2

; --- trame de démarrage ÉCRITE DIRECTEMENT en TXFIFO (G1 : évite
;     l'appel tx_push à l'init — tx_push n'a plus qu'un site d'appel,
;     rx_drain, où elle est inlinée) ---
        ld hl,tx_data
        ld (hl),0x90
        inc hl
        ld (hl),0x3C
        inc hl
        ld (hl),0x40
        ld a,3
        ld (tx_head),a

; --- bc = 0xFFFD + EI avant la boucle (iff1=1 permanent, zéro DI) ---
        ld bc,0xFFFD
        ei

; ==== boucle serrée v4 (G1 Z8 : priorité cmd > TX en backlog).
; bc = 0xFFFD maintenu. Zéro DI. ====
; Un SEUL poll status par itération, sauvé en last_status. La décision
; TX utilise ce status (éventuellement vieux d'une demi-itération) :
; stale-0 est toujours exact (TXBUSY ne monte que par nos écritures),
; stale-1 est conservateur (retarde au plus une écriture TX d'une
; itération < 320 µs → pas de perte de débit, H1 NOTE-Z6, vérifié par
; T3 tx_bytes=43 en Z6).
loop:
        ld a,0x19               ; poll inliné (G1)
        out (c),a               ; select MSTATUS
        in a,(c)                ; A = status
        ld (last_status),a      ; sauver
        and 0x01                ; RXRDY ?
        jr z,loop_no_rx
        call rx_drain           ; RX servi (prioritaire, buffer puce 1 o)
loop_no_rx:
        ld a,(last_status)
        and 0x02                ; TXBUSY ?
        jr nz,loop_no_tx        ; TX en cours → classification v3
                                ; (le test de backlog n'est pas payé)
        ; --- Z8 : TXBUSY=0, une émission TX pourrait démarrer ---
        ; test de backlog CMDFIFO (SPSC : head écrit par l'ISR seul,
        ; tail par la boucle seule — pas de lecture déchirée)
        ld a,(cmd_head)
        ld d,a
        ld a,(cmd_tail)
        cp d
        jr z,loop_tx_service    ; backlog vide → service TX (v3)
        ; backlog non vide → COMMANDES PRIORITAIRES, TX différé
        ld a,(last_status)
        and 0x01                ; RXRDY → charge
        jr nz,loop_cmd_one      ; 1 cmd max, TX différé
        jr loop_idle            ; idle : garde 4, TX différé
loop_tx_service:
        call tx_try_pop         ; TX servi si TXFIFO non vide → A = 1/0
        ld d,a                  ; D = tx_served (lu plus bas, chemin TXBUSY=0)
loop_no_tx:
        ld a,(last_status)
        and 0x01                ; RXRDY ?
        jr nz,loop_cmd_one      ; RX servi → charge (1 cmd max)
        ld a,(last_status)
        and 0x02                ; TXBUSY ?
        jr nz,loop_idle         ; TX en cours, rien à transporter → idle
        ld a,d                  ; D = tx_served (TXBUSY=0 : tx_try_pop a tourné)
        or a
        jr nz,loop_cmd_one      ; TX servi → charge
loop_idle:
        ; --- idle : drain CMDFIFO jusqu'à 4 commandes (garde G2,
        ;     max sous le budget spec 1120 — dérivation NOTE-Z6 §3) ---
        call cmd_apply          ; A = 1 si appliqué, 0 si vide
        or a
        jr z,loop_end
        call cmd_apply
        or a
        jr z,loop_end
        call cmd_apply
        or a
        jr z,loop_end
        call cmd_apply
loop_end:
        jr loop
loop_cmd_one:
        call cmd_apply          ; 1 commande max en charge
        jr loop

; ==== rx_drain : lit $18 (inliné), pousse RXFIFO + écho TXFIFO ====
; (rx_push et tx_push INLINÉS ici — G1, site d'appel unique).
; Clobber a,d,e,hl,f. bc préservé.
rx_drain:
        ld a,0x18               ; lecture $18 inlinée
        out (c),a
        in a,(c)                ; A = octet (efface RXRDY)
        ld e,a                  ; E = octet
        ; --- rx_push inliné (E = octet → RXFIFO) ---
        ld a,(rx_head)          ; head (1 seule lecture)
        ld l,a
        ld h,0xF2               ; HL = &rx_data[head]
        inc a
        and 0x3F                ; A = next
        ld d,a                  ; D = next
        ld a,(rx_tail)
        cp d                    ; plein ssi next == tail (F3)
        jr z,rx_drain_ovf
        ld a,e
        ld (hl),a               ; store RXFIFO
        ld a,d
        ld (rx_head),a          ; head = next
        ld hl,(push_cnt)        ; push_cnt++ (16 bits, preuve)
        inc hl
        ld (push_cnt),hl
        ; --- tx_push inliné (E = octet → TXFIFO, écho) ---
        ld a,(tx_head)          ; head (1 seule lecture)
        ld l,a
        ld h,0xF3               ; HL = &tx_data[head]
        inc a
        and 0x3F
        ld d,a                  ; D = next
        ld a,(tx_tail)
        cp d
        jr z,rx_drain_txovf
        ld a,e
        ld (hl),a               ; store TXFIFO (écho)
        ld a,d
        ld (tx_head),a          ; head = next
        ret
rx_drain_ovf:
        ld a,(rx_ovf)
        inc a
        ld (rx_ovf),a
        ; l'écho TX est tout de même tenté (le octet RX est sauvé en E)
        ld a,(tx_head)
        ld l,a
        ld h,0xF3
        inc a
        and 0x3F
        ld d,a
        ld a,(tx_tail)
        cp d
        jr z,rx_drain_txovf
        ld a,e
        ld (hl),a
        ld a,d
        ld (tx_head),a
        ret
rx_drain_txovf:
        ld a,(tx_ovf)
        inc a
        ld (tx_ovf),a
        ret

; ==== tx_try_pop : si TXFIFO non vide, pop et écrit $18 (G1 : octet ====
; gardé en E, pas de push/pop). Une seule lecture de tx_tail.
; → A = 1 si une émission a été écrite, 0 si TXFIFO vide (utilisé par
; la détection d'idle G2).
tx_try_pop:
        ld a,(tx_head)
        ld d,a                  ; D = head
        ld a,(tx_tail)          ; tail (1 seule lecture)
        cp d                    ; vide ssi head == tail
        jr z,tx_empty
        ld l,a
        ld h,0xF3               ; HL = &tx_data[tail]
        ld e,(hl)               ; E = octet à émettre
        inc a
        and 0x3F
        ld (tx_tail),a          ; tail = next
        ld a,0x18               ; select MDATA
        out (c),a
        ld bc,0xBFFD
        ld a,e                  ; octet (E préservé)
        out (c),a               ; écrire → TX démarre
        ld bc,0xFFFD            ; restaurer bc
        ld a,1                  ; retour : émis
        ret
tx_empty:
        xor a                   ; retour : rien émis
        ret

; ==== cmd_apply : applique UNE commande CMDFIFO (wr_reg inliné, G1). ====
; → A = 1 si appliqué, 0 si vide. Producteur = ISR, consommateur =
; boucle (SPSC). Clobber a,d,e,hl,f. bc restauré à 0xFFFD.
cmd_apply:
        ld a,(cmd_head)
        ld d,a                  ; D = head (test vide)
        ld a,(cmd_tail)         ; tail (1 seule lecture)
        cp d
        jr z,cmd_none           ; vide
        add a,a                 ; A = 2*tail
        ld l,a
        ld h,0xF4               ; HL = &cmd_data[tail]
        srl a                   ; A = tail (était 2*tail)
        inc a
        and 0x3F
        ld (cmd_tail),a         ; tail = next (AVANT de charger reg/val)
        ld a,(hl)               ; A = reg (à +0)
        inc hl
        ld e,(hl)               ; E = val (à +1)
        out (c),a               ; select reg (bc=0xFFFD)
        ld bc,0xBFFD
        ld a,e                  ; val
        out (c),a               ; écrit registre
        ld bc,0xFFFD            ; restaurer bc
        ld a,1                  ; retour : appliqué
        ret
cmd_none:
        xor a                   ; retour : vide
        ret

; ==== ISR frame 50 Hz (IM 2, vecteur 0xF0FF). Inchangée vs v2 sauf ====
; G3 : mp_last teste le nibble haut (tous canaux). Ne touche pas au bus.
isr:    push af
        push bc
        push de
        push hl
        ld hl,(isr_cnt)
        inc hl
        ld (isr_cnt),hl
isr_loop:
        ld a,(rx_head)
        ld d,a
        ld a,(rx_tail)
        cp d
        jr z,isr_done
        ld h,0xF2
        ld l,a
        ld a,(hl)               ; A = octet
        ld e,a
        ld a,(rx_tail)
        inc a
        and 0x3F
        ld (rx_tail),a
        ld hl,(pop_cnt)
        inc hl
        ld (pop_cnt),hl
        ld a,e
        call midi_parse
        jr isr_loop
isr_done:
        pop hl
        pop de
        pop bc
        pop af
        ei
        reti

; ==== midi_parse : A = octet. Running status. G3 : multi-canaux. ====
midi_parse:
        cp 0x80
        jr c,mp_data
        ld (parse_status),a       ; running status = ce status
        cp 0xF0
        jr z,mp_sys
        call mp_setlen
        ld (parse_rem),a
        ret
mp_sys:
        xor a
        ld (parse_status),a
        ld (parse_rem),a
        ret
mp_data:
        ld d,a                    ; D = data byte courant
        ld a,(parse_rem)
        or a
        jr nz,mp_indata
        ld a,(parse_status)
        or a
        jr z,mp_ignore
        call mp_setlen            ; running status → nouveau message
        ld (parse_rem),a
mp_indata:
        ld a,(parse_rem)
        dec a
        ld (parse_rem),a
        jr z,mp_last
        ld a,d
        ld (parse_d1),a
        ret
mp_last:                          ; message complet, D = dernier data
        ld a,(parse_status)
        and 0xF0                  ; G3 : nibble haut → tous canaux
        cp 0x90                   ; Note On (tout canal) ?
        jr z,mp_noteon
        cp 0x80                   ; Note Off (tout canal) ?
        jr z,mp_noteoff
        ret                       ; autre message → ignoré (parsé)
mp_noteon:                        ; parse_d1 = note, D = vélocité
        ld a,d
        ld (mp_vel),a
        ld a,(parse_d1)
        ld e,a                    ; E = note
        ld d,0x11                 ; D = CUTOFF
        call cmd_push             ; pousse (CUTOFF, note)
        ld a,(mp_vel)
        ld e,a                    ; E = vélocité
        ld d,0x13                 ; D = VOLUME
        call cmd_push             ; pousse (VOLUME, vélocité)
        ret
mp_noteoff:
        ld e,0
        ld d,0x13
        call cmd_push             ; pousse (VOLUME, 0)
        ret
mp_ignore:
        ret

; mp_setlen : A = status → A = nb data bytes (0/1/2). Clobber a,e,f.
mp_setlen:
        ld e,a
        and 0xF0
        cp 0xC0
        jr z,msl_1
        cp 0xD0
        jr z,msl_1
        cp 0xF0
        jr z,msl_0
        ld a,2
        ret
msl_1:
        ld a,1
        ret
msl_0:
        xor a
        ret

; ==== cmd_push : D = registre, E = valeur → CMDFIFO. Producteur = ISR. ====
; Inchangée vs v2. Clobber a,b,hl,f. Préserve d,e. Contexte ISR uniquement.
cmd_push:
        ld a,(cmd_head)
        inc a
        and 0x3F
        ld b,a
        ld a,(cmd_tail)
        cp b
        jr z,cmd_push_ovf
        ld a,(cmd_head)
        add a,a
        ld h,0xF4
        ld l,a
        ld a,d
        ld (hl),a
        inc hl
        ld a,e
        ld (hl),a
        ld a,b
        ld (cmd_head),a
        ret
cmd_push_ovf:
        ld a,(cmd_ovf)
        inc a
        ld (cmd_ovf),a
        ret

; ==== routines bus : init (DI, mono-thread) uniquement en v3 ====
; (la boucle inline ses transactions ; l'ISR ne touche pas au bus).
rd_reg: ld bc,0xFFFD
        out (c),a
        ld bc,0xFFFD
        in a,(c)
        ret

wr_reg: ld bc,0xFFFD
        out (c),a
        ld bc,0xBFFD
        ld a,e
        out (c),a
        ld bc,0xFFFD
        ret

        end
