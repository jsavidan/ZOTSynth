; phantasie3.asm — Z13 : player « Phantasie III » (SNDH Atari ST extrait)
; pour SPA-8913 / AY-3-8912 — Spectre 48K, bootable par image .tap.
;
; Musique : flux d'événements 3 canaux produits par
; tools/phantasie/extract_events.py depuis la trace YM STonSynth du SNDH.
; Rejeu à 50 Hz par ISR IM 2 (INT ULA de frame, vecteur lu en $FEFF).
; Touche ESPACE : bascule du filtre SPA-8913 (détection préalable
; ID $16 = $89 ; border rouge = filtré, blanc = défauts reset).
;
; Assemblage : python3 scripts/z80asm.py src/phantasie3.asm -o player.bin
; MUS_ADDR est réécrit par tools/phantasie/make_tap.py (point fixe :
; MUS_ADDR = $8000 + taille du player).

MUS_ADDR equ $9000          ; réécrit par make_tap.py

AY_SELECT equ $FFFD
AY_DATA   equ $BFFD
SPA_ID    equ $16
SPA_IDVAL equ $89
SPA_CONFIG equ $10
SPA_CUTOFF equ $11
SPA_RES    equ $12
; filtre « démo » (audible) :
FILT_CONFIG equ $00         ; LP
FILT_CUTOFF equ $40         ; fc ≈ 40*300^(64/127) ≈ 709 Hz
FILT_RES    equ $0A         ; Q ≈ 0,5+3,5*10/15 ≈ 2,8
; retour « brut » = défauts reset (quasi transparent) :
RAW_CONFIG equ $00
RAW_CUTOFF equ $7F
RAW_RES    equ $00

        org $8000

start:
        di
        ld sp,$F000
        call init_all
        ; table IM 2 à $FE00 : motif d'octets [hi,lo] répété sur
        ; $FE00-$FFFF. Le vecteur est lu au mot ($FEFF,$FF00) — adresse
        ; IMPAIRE (bus=$FF) : il faut octet impair = lo, octet pair = hi
        ; pour que le mot lu vaille isr quel que soit l'alignement.
        ld hl,$FE00
        ld de,isr
        ld b,0
im2_fill:
        ld (hl),d             ; octet pair = octet FORT de isr
        inc hl
        ld (hl),e             ; octet impair = octet FAIBLE de isr
        inc hl
        djnz im2_fill
        ld a,$FE
        ld i,a
        im 2
        ei
main_loop:
        call poll_key
        call apply_toggle
        jr main_loop

; --- init_all : détecte la SPA-8913 puis reset musical ---
; La lecture AY se fait via $FFFD (A14=1 → sound_data sur le core MiST ;
; $BFFD en lecture renvoie $FF). Hors SPA, l'index est masqué à 4 bits :
; $16 → registre 6 (bruit) ≠ $89 → détection négative, aucune écriture
; $10+ n'aura lieu (sécurité AY nu).
init_all:
        ld bc,AY_SELECT
        ld a,SPA_ID
        out (c),a           ; select $16
        in a,(c)            ; lire la donnée (bc toujours $FFFD)
        cp SPA_IDVAL
        jr z,ia_spa
        xor a
        ld (spa_present),a
        jr ia_reset
ia_spa:
        ld a,1
        ld (spa_present),a
ia_reset:
        call reset_all
        ret

; --- reset_all : réécrit le bloc d'init AY + réinitialise les 3 flux ---
; Appelé à l'init et à chaque boucle de tune (depuis l'ISR).
reset_all:
        xor a
        ld (loop_request),a
        ; bloc d'init : 14 paires (reg,val) à MUS_ADDR+6
        ld hl,MUS_ADDR+6
        ld b,14
ra_loop:
        ld a,(hl)           ; reg
        inc hl
        ld d,a              ; d = reg (DE préservé par ay_write)
        ld a,(hl)           ; val
        inc hl
        ld (ay_val),a
        ld a,d
        call ay_write       ; préserve HL,BC,DE
        djnz ra_loop
        ; flux : counter = premier delta, stream = pointeur APRÈS le delta
        ; (l'ISR lit le tag à (DE) — il doit pointer sur le tag, pas sur
        ; l'octet de delta)
        ld hl,(MUS_ADDR)
        ld a,(hl)
        inc hl
        ld (chan0),a
        ld (chan0+1),hl
        ld hl,(MUS_ADDR+2)
        ld a,(hl)
        inc hl
        ld (chan1),a
        ld (chan1+1),hl
        ld hl,(MUS_ADDR+4)
        ld a,(hl)
        inc hl
        ld (chan2),a
        ld (chan2+1),hl
        ; périodes courantes = valeurs du bloc d'init (regs 0..5 :
        ; paire k à MUS_ADDR+6+2k, valeur à +7+2k)
        ld a,(MUS_ADDR+7)
        ld (chan0+3),a
        ld a,(MUS_ADDR+9)
        and $0F
        ld (chan0+4),a
        ld a,(MUS_ADDR+11)
        ld (chan1+3),a
        ld a,(MUS_ADDR+13)
        and $0F
        ld (chan1+4),a
        ld a,(MUS_ADDR+15)
        ld (chan2+3),a
        ld a,(MUS_ADDR+17)
        and $0F
        ld (chan2+4),a
        ret

; --- isr : ISR IM 2, appelée à 50 Hz (INT ULA de frame) ---
isr:
        push af
        push bc
        push de
        push hl
        ld hl,chan0
        xor a
        ld (per_base),a
        ld a,8
        ld (vol_base),a
        call proc_chan
        ld hl,chan1
        ld a,2
        ld (per_base),a
        ld a,9
        ld (vol_base),a
        call proc_chan
        ld hl,chan2
        ld a,4
        ld (per_base),a
        ld a,10
        ld (vol_base),a
        call proc_chan
        ld a,(loop_request)
        or a
        jr z,isr_done
        call reset_all
isr_done:
        pop hl
        pop de
        pop bc
        pop af
        ei
        ret

; --- proc_chan : traite un canal pour ce frame ---
; Entrée : HL = &struct canal (+0 counter, +1 stream_lo, +2 stream_hi,
;          +3 per_lo, +4 per_hi) ; (per_base)/(vol_base) en RAM.
; ay_write préserve BC,DE,HL : seuls A est modifié.
proc_chan:
        dec (hl)              ; counter--
        ret nz                ; pas d'événement ce frame
        inc hl                ; → stream_lo
        ld e,(hl)
        inc hl                ; → stream_hi
        ld d,(hl)             ; DE = pointeur de flux
        inc hl                ; → per_lo
        inc hl                ; → per_hi (HL = &per_hi pendant la boucle)
pc_evloop:
        ld a,(de)             ; tag
        inc de
        cp $FF
        jr z,pc_end
        ld b,a                ; sauvegarde tag
        and $0F
        ld c,a                ; c = typ
        ld a,c
        cp $0F
        jr z,pc_next          ; wait : no-op (fractionne les longs deltas)
        cp $03
        jr z,pc_mixer
        cp $02
        jr z,pc_vol
        cp $01
        jr z,pc_delta
        ; typ 0 : période absolue (payload lo,hi)
        ld a,(de)             ; lo
        inc de
        dec hl                ; → &per_lo
        ld (hl),a
        inc hl                ; → &per_hi
        ld a,(de)             ; hi
        inc de
        and $0F
        ld (hl),a
        call pc_write_per
        jr pc_next
pc_delta:
        ld a,(de)             ; delta signé
        inc de
        ld b,a
        dec hl                ; → &per_lo
        ld a,(hl)
        add a,b               ; per_lo += delta (mod 256), C = carry out
        ld (hl),a
        inc hl                ; → &per_hi
        jr c,pd_carry
        bit 7,b
        jr z,pd_done          ; delta ≥ 0 sans carry → rien
        dec (hl)              ; delta < 0 et borrow → per_hi--
        jr pd_done
pd_carry:
        bit 7,b
        jr nz,pd_done         ; delta < 0 avec carry → pas de borrow
        inc (hl)              ; delta ≥ 0 avec carry → per_hi++
pd_done:
        call pc_write_per
        jr pc_next
pc_vol:
        ld a,(de)
        inc de
        ld (ay_val),a
        ld a,(vol_base)
        call ay_write
        jr pc_next
pc_mixer:
        ld a,(de)
        inc de
        ld (ay_val),a
        ld a,7
        call ay_write
        jr pc_next
; écrit per_lo/per_hi du struct vers per_base/per_base+1.
; Entrée/sortie : HL = &per_hi. Préserve BC,DE (ay_write).
pc_write_per:
        dec hl                ; → &per_lo
        ld a,(hl)
        ld (ay_val),a
        ld a,(per_base)
        call ay_write
        inc hl                ; → &per_hi
        ld a,(hl)
        and $0F
        ld (ay_val),a
        ld a,(per_base)
        inc a
        call ay_write
        ret
pc_next:
        ld a,(de)             ; delta suivant
        inc de
        or a
        jr z,pc_evloop        ; delta 0 → même frame
        ; ranger DE dans le struct et counter = delta
        dec hl                ; → &per_lo
        dec hl                ; → &stream_hi
        ld (hl),d
        dec hl                ; → &stream_lo
        ld (hl),e
        dec hl                ; → &counter
        ld (hl),a
        ret
pc_end:
        ; fin de flux : demander la boucle globale (reset après les 3 canaux)
        dec hl                ; → &per_lo
        dec hl                ; → &stream_hi
        ld (hl),d
        dec hl                ; → &stream_lo
        ld (hl),e
        dec hl                ; → &counter
        xor a
        ld (hl),a
        ld a,1
        ld (loop_request),a
        ret

; --- ay_write : A = n° registre, (ay_val) = valeur ---
; Préserve BC,DE,HL ; seul A est modifié.
ay_write:
        push bc
        ld bc,AY_SELECT
        out (c),a             ; select
        ld a,(ay_val)
        ld bc,AY_DATA
        out (c),a             ; data
        pop bc
        ret

; --- spa_write : A = n° registre étendu, E = valeur (DE libre) ---
spa_write:
        ld d,a                ; d = reg
        ld a,e
        ld (ay_val),a
        ld a,d
        call ay_write         ; préserve DE
        ret

; --- apply_toggle : bascule le filtre si demandé et SPA présente ---
apply_toggle:
        ld a,(toggle_request)
        or a
        ret z
        xor a
        ld (toggle_request),a
        ld a,(spa_present)
        or a
        ret z                   ; pas de SPA-8913 → ignoré (sécurité AY nu)
        ld a,(filter_on)
        or a
        jr nz,at_raw
        ; --- activer le filtre démo ---
        ld a,1
        ld (filter_on),a
        ld a,2
        out ($FE),a             ; border rouge
        ld a,SPA_CONFIG
        ld e,FILT_CONFIG
        call spa_write
        ld a,SPA_CUTOFF
        ld e,FILT_CUTOFF
        call spa_write
        ld a,SPA_RES
        ld e,FILT_RES
        call spa_write
        ret
at_raw:
        ; --- retour aux défauts reset (quasi transparent) ---
        xor a
        ld (filter_on),a
        ld a,7
        out ($FE),a             ; border blanc
        ld a,SPA_CONFIG
        ld e,RAW_CONFIG
        call spa_write
        ld a,SPA_CUTOFF
        ld e,RAW_CUTOFF
        call spa_write
        ld a,SPA_RES
        ld e,RAW_RES
        call spa_write
        ret

; --- poll_key : détecte un front d'appui sur ESPACE ---
poll_key:
        ld a,$7F
        in a,($FE)              ; port $7FFE : ligne 7, bit 0 = SPACE (actif bas)
        bit 0,a
        jr z,pk_down
        ld a,(key_prev)
        or a
        ret z                   ; déjà relâchée
        xor a
        ld (key_prev),a
        ret
pk_down:
        ld a,(key_prev)
        or a
        ret nz                  ; déjà enfoncée (anti-rebond)
        ld a,1
        ld (key_prev),a
        ld (toggle_request),a
        ret

; --- données ---
ay_val:         db 0
per_base:       db 0
vol_base:       db 0
spa_present:    db 0
filter_on:      db 0
toggle_request: db 0
key_prev:       db 0
loop_request:   db 0
; structs canaux : counter, stream_lo, stream_hi, per_lo, per_hi
chan0:          db 0,0,0,0,0
chan1:          db 0,0,0,0,0
chan2:          db 0,0,0,0,0

        end
