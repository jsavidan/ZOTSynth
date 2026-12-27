# Transcription fidele de p_envelope_shape + p_envelope_freq (YM2149.vhd du core MiST)
# Tick = une pulsation env_ena. env_reset applique immediatement (ecriture R13).

def run_shape(reg13, steps=80, ep=1):
    vol = 0; inc = 1; hold = 0
    # env_reset initial (comme apres RESET_L=0 puis ecriture R13) :
    # p_wdata met env_reset=1 a l'ecriture de R13 ; p_envelope_shape charge l'etat initial.
    if (reg13 >> 2) & 1 == 0:  # ATTACK=0
        vol = 31; inc = 0
    else:
        vol = 0; inc = 1
    hold = 0
    out = [vol]
    for _ in range(steps):
        # un tick env_ena (EP=1 => env_ena a chaque ena_div)
        is_bot    = (vol == 0)
        is_bot_p1 = (vol == 1)
        is_top_m1 = (vol == 30)
        is_top    = (vol == 31)
        old_vol, old_inc, old_hold = vol, inc, hold
        if not old_hold:
            vol = (vol + (1 if old_inc else -1)) % 32
        cont = (reg13 >> 3) & 1
        alt  = (reg13 >> 1) & 1
        hld  = reg13 & 1
        if cont == 0:
            if old_inc == 0:
                if is_bot_p1: hold = 1
            else:
                if is_top: hold = 1
        else:
            if hld == 1:
                if old_inc == 0:
                    if alt:
                        if is_bot: hold = 1
                    else:
                        if is_bot_p1: hold = 1
                else:
                    if alt:
                        if is_top: hold = 1
                    else:
                        if is_top_m1: hold = 1
            elif alt == 1:
                if old_inc == 0:
                    if is_bot_p1: hold = 1
                    if is_bot: hold = 0; inc = 1
                else:
                    if is_top_m1: hold = 1
                    if is_top: hold = 0; inc = 0
        out.append(vol)
    return out

names = {
 0:"0 0 0 0 \\___" , 1:"0 0 0 1 \\___", 2:"0 0 1 0 \\___", 3:"0 0 1 1 \\___",
 4:"0 1 0 0 /___", 5:"0 1 0 1 /___", 6:"0 1 1 0 /___", 7:"0 1 1 1 /___",
 8:"1 0 0 0 \\\\\\\\", 9:"1 0 0 1 \\___", 10:"1 0 1 0 \\/\\/", 11:"1 0 1 1 \\---",
 12:"1 1 0 0 ////", 13:"1 1 0 1 /---", 14:"1 1 1 0 /\\/\\", 15:"1 1 1 1 /___"}
for s in range(16):
    seq = run_shape(s, 70)
    # compacte : valeurs aux 40 premiers ticks + valeur finale
    print(f"shape {s:2d} ({names[s]}): first40={seq[:40]}")
    print(f"           final(70 ticks)={seq[-1]}  min={min(seq)} max={max(seq)}")
