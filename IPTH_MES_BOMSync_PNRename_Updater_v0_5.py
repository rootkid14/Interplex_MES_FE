#!/usr/bin/env python3
"""MES Manual BOM SYNC v0.5 (source-only, staging first).

Run from Interplex_MES_BE or its parent directory:
  python ../Interplex_MES_FE/IPTH_MES_BOMSync_PNRename_Updater_v0_5.py --scan
  python ../Interplex_MES_FE/IPTH_MES_BOMSync_PNRename_Updater_v0_5.py --apply --accept-reviewed-candidate
  python ../Interplex_MES_FE/IPTH_MES_BOMSync_PNRename_Updater_v0_5.py --verify

Only two Frontend files are touched. No DB schema, log cleaner,
ECN acknowledgement, or Backend endpoints are modified.
"""
from __future__ import annotations
import argparse,base64,hashlib,io,json,os,shutil,sys,tempfile,zipfile
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path

VERSION = '0.5.0-MANUAL-BOMSYNC-PN-RENAME-STAGING'
BASELINES = {'Interplex_MES_FE/src/store/ModelConfigStore.js': '91cf3c45d811e8ef4bcb164980494d28a51d43094d3d35c4d000fdcfaa15d47a', 'Interplex_MES_FE/src/pages/BomConfig.jsx': '417dffdc4eaf42202b9bd565561cece07799cca938c0fc57f991a681300777f8'}
TARGETS = {'Interplex_MES_FE/src/store/ModelConfigStore.js': 'fc78cd11782911c03a36284e8bd7849f3608191fb7d09f754ddefa40dce23777', 'Interplex_MES_FE/src/pages/BomConfig.jsx': '84c56ec91471a5f16384b32801102c2034e0e6853e2b2a4a8a1b905534431612'}
PAYLOAD_B85 = (
    'P)h>@6aWAK2mk>!om~ahE!(R!004>0001rk002pDbY*gIY-M;~O+`~*Mnx}ka$_%ZbZ>HHFHLV`Wo$!lZf0p`Q*>`~WiD!S)qVYM8%dVf@A@lB#$YI7=(gvQ9|CGM0xi',
    ')tZzM`XQRAKH1iMAHq+XNV+-}mgR!d+n3tWH%0dDVt1efHH&2AQVv)RoqkRS)xNCHH&^M5FRN!~|&cQ-}Zo|(=3;1Rp4t6sf&_3C}qd+~UZW>aw~23ZtNBQY1JSvnSXe',
    'l*LcVKTh4z7nezC+WDg-_b3C;9fY1@A1<+>%ue~r^9Hpl_sb0S;+_VcEE2Zu^C{NN3GfP{9u}9k^17Eegf@Q?%fl+?SnrNhkLtC@nCOPgd+fYcp(O1mc>yn4wHB);zS@',
    '&_eSB5F4o2KD4K}rc_i{Edl6+K%tZ)&rdd3_5NRUv@I@4?066(nBxyDdNAZuM;USE^A=YNlUtMf`A`YfmoSe~bvAHQ~wR!+g#%u7u^l&nXvaK+W*6Ix7_G~hW2Z+qA6s',
    'DF$$utKL6A?no5I~rUVSIWTW$=QgF^XP9qdXAZ2qDbl5xf||tj^Okj{wMsCKjwjuLw~LY!<!*C_8yRgNXyI37|D^2u5sgHi~kB{BlLe4^GorGK7{%^iu4G6NFa1nq=w8',
    'C>mowN5|&z%W(7@yN;*uj(X!i#gBgs?drj4nzh5hISsAG5+XijU^auNPoqK7i^l1TXo%lfPg}_#%3)pQ+q%f2=`2gusRs#E2y@*~sK;*ujZf^&EW)}T*P8tiet*0f<be',
    '79#RLG{*buc|>&es4`d`%Q5?D1Dt?Y(N0X!z6UXH+HtTI(7oCT9ve!lkXgG(H5&UDFin2TsUnO;28U&A6t)CDa?a31Ds_)%Sa_#v-Oa28GFqg8;G2U38F${}&qKyg#Rl',
    'O8@7Yad*CozBHQ@xdkbI<Fh3<_s6N&1KsL56*4o^e<8aqhxR%kA^_K^m<PJ>X$kF+&lR}G?)gkQn)YeWieE<b~H&EB7=v=b(ebZS;e{`s#Y!ZC4{_HjhQ?hM{5)8ZV~_',
    'k%cl90c*?j+=FMmIy1{1=o6tgx<2+Y*B)SH0MF_Zk5eW$d!Tij^4Woc5SR4gGfLrVUF)4?r!={=8b6{FKzZhn~9eT8Zm)pCu$q>H4-FqpZf2*OGoBcXC50kU#k8Bqwx7',
    'ovzwZX*TD>-Q(ljC)VHok#PO-+H4i1dKZ0`*42r!zPP;Gx?=p-K5>m5bq0*9Vt{ujk_b{>5LZZE5XF`F}W14$@gRfOFtfOfxvTkg?!_Hkf7l1i?u);NPhTfv%$$aXQQ4',
    '1i`~?D00GnAUm|Ms>lgpY6u&sCgX1Yw)<c1g-bPBL(}G*cLGeSN2C)8JoGLEoS}J~BaOGe-*0!f#Yq+>gL82bonoU$Q4-;%5lr-ef^alSUq-_KyXpfv5Dif>oTPC=ycd',
    'uECZZ!GEaCY(O2eUe3BUsv1_lWe1_=j7JcFTzYElB)1IpsjNQ5Uje5#~_jNv^%oVH(0Bm5Kx-2j>5A{ppiOh_j%8#E%cX-FvcLs&jOfssAb8)6tu=+S+>;gK5o=_leJ|',
    'C2f_b(X%QPuf|QW@|MZlN*fUF)UK_Y7j*@4W1c;i7bp)U!oJ&I1g&HI>^%2l*ltA%3|OpOHgF|_B(hKCsBA7S#vcAu#Ri$ZWop{i^GxG&yQO>4~WwnRBi@Hu$#e{m=re',
    'Rd0BfNJCx(9v!RH+XIpVLn2kURLo{X)Nnx<L7<Wt&h&$S^f!U6#<8U~{j@QlZY>i%q7ddq`1$qTCgI?e?j!}eTAYm17N=*<=<0;IPXp;aKhZpd0Fq#b`(_@;zmqfVKm<',
    'SU9$l*|iy^;W|@Q<?*k=}9hle`f)JP^oXHbO2Kz6^m_BthD9P-lniYD0dq8NkjB0q^$#?dq)~2eq;+ya?i){=cS~LK)J-1i{PHj#nEGQ6Tp@BV2S-1IbHR8_7vvpFeYu',
    '4p5ILqX-zn2v263xSH$k;Xxn%#v@6jfVu&kZZMeYHxQqKP5_H+x&ui8R$mW14xdN4>|qFdEg!&U4^fIArRj52Az=Q@B0$-gGV@VrcNb<uxTu?J+IO+%@>M=`tS14e1ZS',
    '{yG_mt)R<I<uw+fCVDO$0hkHp8eL_<s(S!;W%EAT*p#RMV)-U_=oP7~n17jPVfNgl(4CP1q>{4}+g`Jd)#vJG@3faPTA3`JD>nZuHdLt@@fB4W<@InYd~v5pi(N+6;af',
    '!G@j@ymudnN4w7K~w5H>hAU0+b;jcE(c6+A#cqSq#~m7Y=#FM_lpDsavh&1Yq0-;2thH8Pw1S1*`>%_Vf1m`oB)W2{VqyVFT&9*vUNjx;3|jf^1C>f0#cW_7xO*(_CcD',
    'CqA<C=q@}vXb9V=KfRQ3!#JSX39j0C?=OH0F&@pJXAV=NtV|CEufIf}!sBpMTC3uUdL5!nmh<pTz=dg1ZSz92sQx;W*L&PuW9^){34kUx5!-p0d55%7y>~%f0H=m86HO',
    'OM^LGmz;Mne*yQzi}+Xyy&%Jo=Zf1glSuYWf(fHEIt)eOKoY{IriG_=(aY{BIi=f%Oq>mfDjvdk*XY+EWW;+GFl>pC0W^YR8sD#N!92@d&<HqhA&c$!P%7r8mctoJhV@',
    'Cos>=Z&J4v4CG%uqSbyD5ou&0{mBQ&)aD2tey02ZAs*(EM{D#ai;(f@h3ZL33P#O9KHMSHYVpQ>xsTdd`D<n!!_Lr18U*NO(AmZ_g6HVBXMsV;mRtInL#9)jc48D82`8',
    'Q83a30wT{1uoEVWUa9$M+euUj&V*9QqFdOn6>C%lgjrr~s!iw$QAD9&`c2kl<JCSa!B_LG`uirVhpcIRQIy<J;(``FXOE~l;@z?xjny~f+|>8ai){-B5Z+pT`PrgfIhl',
    'I^wT4$@GAc9{_C0O`@OuL~=F$*j!PNAoDcDOA!59@*7XlVYo6!+LRCpf+6@)qiR4c6VU6Q+VKZgb%7eM*g`Sp-?g`!S!}~rwzD<ZU|Rv6>EV<zd98NAQlE_zQ_jn*}CN',
    '2-l))$Cjoy{4gm95Rht0iWJ9c4@Rtk6x+|%O&~3w*Gn+h2LlDh38Ns{(8j_f77D~-sIUhBL!|tcuy(isTL(51=N~#0<Fl?gc3)|S*La;x2?cKf4VSAV_U>Ia-O;>RsSd',
    'WQ>gfbk!=PW(c#M~LN4Z?evgec?S5R!sfSs0|*FaW(Z9Lj_2aZI|_KuPH=JYJy00aCq`P=lJ>6v85XVl4*qq)4xjEDCa57AlJq?gi4^P{10c&>F<32sC_DOaU$_er6Gh',
    'b?_UxUBLbH(Vma8YNp`5mu3?f5v8MHjB0tl4l=eFrlPyohpuoDjlv9l5*7kiVLW2%Aerq@ar7*G2JyUQHA#`iK!zQ7US{D_%b|=gr0K2NnqD2Z8c2|{$T1eh)~P{X@|n',
    'T9so~Rxt0U3tJx+$vIs+Bc4zl+KJgOJQB{LMawH8!2_gZ^<$=XAVNx6kw$e*1{%DO9!ywA$_Rn;CU+dVdw>pir$vn_guJ8iMsIXLKaABl%OfMDye*K2qCqTg$`YYls2k',
    '*TP9zwArflcHZ*a5kf`)Gg^$*{+CQ#XeEoT~>4z-R0-;L<#b+pC%b?#2Fc9ZP{IKFS&nuMuEuLmII0fs23=jkzkMVA^KUyQFew_lb9?iFCuM7%RyP;zGgWzfGw0xP$?j',
    '_hd79|rl8#^&V&(yNi%<*z<3QBdXx^H<E~88z&48Etea#gX6Xb?a11r9ocyby=&)f4Pjg$!JDI_-591`x&-cR%vTcE+2deB8x+EuCH}#~uOCTRm%d#G8VvfbRK{KO2S^',
    '8FQk<xg{;VZU9BI}2>hj!EG)wCg3l|MU3!U>=pp2qnOJg0Hs&+tbV`X{z0(}0)*%mlJJ(N;~rxDm_&uOA1~5EgE_i!)@=ST|C$R!pa0JL{&vpQo^3Kt!livXo3a7JIH~',
    'LLyMgrd48)+sop!7)fK-_&r4~+bf3xo*T4A46GcA^)HDRoUdf3q)g^(4%+JM+>pWnu`G?p$_bOPkn}He9w|tqX_ZMxDr^=Cm}CHwm}HE++;tca;X(N;Wl(;Qj(fNnl^C',
    'dHbB`EZ2ZZAUG(xyzfOKq*bPjZ9V^H9^84KiwXRq?hAkGiM)2IVW4#(*luxvyneEmH#!`dzkGkMD~hRoFNl`vqOd38pK^+7zentMp$HN{1PiA&(&m#s|DnPNlbcR?qMB',
    'phV2ZFv?SNj_bp&Wc*DtpIx(?+$vTwdSk(@pN5B8%9N!+8qaDAcN;PpQGozs7KF9O-*K_5vYuo*MK*?Hyvf_D$w$l<?xUuDN<LJqcw0;MBBWxA(e;a<rv!)=ZG*CNf`g',
    '_dlYF5)a<}U*d_jzr$+ufjbBAWmV2c5;Ew)a@B2^jXgA}>`4c!Y24OZtH4}AAhT7^$icM+^DV#7x8|O6IreHBy>2vu7pQ;DyC{ZpZ?`+|(NP{tF%BD1%)%{Kas}Xc){j',
    'yvS(&d-K$-d#lk|5kD??h|$0AJhwDc1MXvknMJa`#yW4XV$;JA)l)uq|<-sFml@EI;~Ii~~?TYwBgB-kPFn91ry+%^W?;m_16{n%C+BsZp1<cC>BvfmEAIKalVE115(?',
    '8INixJ`Gr!Wl~yH2$>S_zOW(052Wq5>C=O1U>TH~7{O$Ea5hrIrkJKfa;^u<sDjdM`QV~S6tx+&$CIbsa7@~Zc>)Ut8W`!a35k6*V+UE+CiE7_9LWrIL<A~}VOj!s2WV',
    'X&CJ&;V?4F(d{^O^xu1|Tzo_;oqW^hz*@jRpwh$d<5ahw9FGj|c>%Lm~tMZQRS9zPOWtuE?yAUlu3lV~&|SH>y2pwPPAZ9nlWtLW#*;uAO_5LotXO7oee)s@&(M{IvCG',
    '36`}4hHEgnKFA&WPzH>{RW1a?ZGVQZz(*rNSlBs%r|`FUYXpG+$c35*sed%Kh6{PFi&`>f?Oew4$x4hDbg~2y!SHM&rofEV`&hMMr*bYhB`K(3W$inAVGYzAwHG{H4e@',
    '3no0y&?WEVqwJ?(Gx7XeILj0e95RW?t{k`57Lg|aX!Ol4ulV$XK=U60Mx_Wg|p*W*Ph~_Ex#9Fn_OO*TddAZ@9mmV%00<keC4<)U0A%qQH&4waA6N|t!Pm;yK7u_w|o=',
    'GasjeQ4SDVaV%Eqrh;eHE6fn`2+FneEVwlM4ZS<}}Xo={kG?EQGau(mO*d5)fKpSOf0c?GBpiurqiApKxdgP!mlT*atdFRG46#oP+2#CH3vzDTb;@b`faz6FCSajy4$e',
    'j{AupeE1<C?CsWNU3(r7k4PWe(P=mv(GI65Ep$g+0>?%pLhYarb8PjtYmE|v9P(gCwn2J4Nnd@|{{kA_ud#C5BnbpHOC{4Z#c2q;1+;MaV21?BCQ3SU4dGw}JOEB5<rz',
    'U1LeN#aJf@DnL-~;sJlm8*j~NjHit2>qMWAe%pi2PuM%G39qk?A<zU|$Go5+sJurvnwm=p&M0JK^6W7X)T-UJVU2Waj1CA#UuahyaLX`?6_$c@4rT(>y;WMRKVXuHI&Y',
    '@ay{0Wuko$^Kra+b6ro4`)EJ(U1%%=tX`JWjX9IU^h<83I<KkmV$i&r{WNgu#<~QuXkN(v{Tr(;&he_P|m=Qkpp9>kaOOlmyGxQ!9_BVmH^vVw)oVOo-&)B)Th=lcXB}',
    '@Ysmq4a?#oL-@KoL%~FR81Y)_;<avh>n&XassnZS!o*U9r691DrtDD*%ENvKM4TXP+U)=Yia#nG!GzO6*{lYQgp*4o!=V$c1IEwFEN=G1_6)|X^W70=)i=(WFISw~0N1',
    'el0H4hax;6eg!(4iibU_`xgkYYSQ=9p9dHasl+_|I}L+}p`tEFVu&czQC5dORMr496$XM>^wQvvkaIEO!|X&9C<<!byi>$kQ_m>V}Nc^W_AtvW1nOt8g?)42Jt!PhC&F',
    ';mUSgXqBV}w7m7W)qT|7MtQB*{=CzEqCLO%XU6?|sgy(;uzA@xju-ey8ibBbONkS`P7X@uPM{c&-(gu?EyLi%#kvt@pdTGBACSx4RR@79Fep;$rTSAn#buC>Z^Hc{`a5',
    'oocntFPUo<H2Uaf``M7+eJSYhM%_gZN?mO>hW4Rgo!;u4yjSF(oRjXrUEKFo?(344Y4>+{NX(*r}Sa1T~^2W?(%v{(}BiGkW@5o6tM3nQAQ9+NI<okaa~FF|R+KO2<4Q',
    'T8TnpG55+OM0$&CD&>7*2<?wn>Fsy{p0fB76rN=S<n1hxLtVL-4D?y<>2IIlks42a*7wU<S_<%RR-sbr65Viv<VtT6-Rdhn^3hNUttnrT(1m_jT6Trw9YrerXd_+$atX',
    '@2i=<Pw38gZ9pY^+yatj`z#1DF$1|8@IH9rVDMdp9sKJ6Qw7++7(0Q=aMrE(p?zVQ@wc?Jm`HUZOVK_-8b2mo$W3R2$&Ir8^GrHnNovLP1eo(Gzxo>G9@eFTT<_`=T9m',
    'F|%eJ2qGO`A9e&00K3!C^7gj&V1*#P)^LoB6Xwr5oJ3esP04yu=X>=%o_?*TtyeR;Ruryu=0m%<)pBFU1F!@o<iZ5t2;~KM9}nK=~f&Du*UEUV`A6MrDCz<KEK3mb(WP',
    'kN8B~w~tcYx~`VRd~Ywv4JMWEe8sF~uvX5@1z37(_d(~;;oji^p?|m4-+GKo`e0{o>(ll&Mb#~icpyhv<$AjiIP30!u{#@0;|cH<U>g4Ayv}wW2pJF`&Zg<zaX7(S1C|',
    '*n06_InLevgyI};G89Z-Sfb2`IlY!zBz<XRk#BP^^yC0jLL6suIQpe+}*AbE(gu{GR?%BHpw(=q-$y2#h+bsg(qzlIZ4zP9XiE#>$lCl;~bEIJ**2}p=gs~8RADTRP2&',
    'oTvkNS;56uqPdu&f0^t94G@IS|;F77^V@QA1^cL5Up<52l~@b!aORmCny)iex}U{j4UV6!gf@+t}P7qb*v1TcA|~LIO!yl86pukNEW_STZ*0-mzwFG#peCi)~7(|sEA6',
    '#;7R(b$9L?=E+wA=DA4^bjH6#50TBPm7W?7Yk7DVZ;md=Fu0ND`1*E~pj#;N0(E1wG&2j5XMXnoFmt2k;_97fri6xfaxXSIzx<qt<<V6dEE>ZR!HY<glQlBk%zsPGVTa',
    '@^1<(s1CRtX4(5WE3)Tb=IHPIv#X4~=<Q4QVlJm$Q?MK;K#}?asNFE0>+cbM7QC=&{sb)sO<Liw*UGL*UtzZiS@E@BE94Rmvq9HlDgtjDN~j&T{Xt4+wjTxYJm3wu=O2',
    '8H|;zaOqxkaA0<<J9lLlmm~2{B8B_bIc6KlmCe6ETlJ#lT()r^GoiV6L-l1o9R`ao9=WSwUiZ~?7B>ob)!g=j_j0rnua9yROUB{fJ>hZG4JKYw-FB)BvhpA!d=}#9j3I',
    'dWSh}(PrYZt%L9`vm122fUbEECvE|$(f=)}^Q$AO;P?c(TgbT+e7%o}M&1CVl_8yA{9QQ>&S=(o3vtXnFePM_H(q|Tb4lt(r>&<Z`{xQzJ!Kxr^cY)Xl#o^(-p6Y`^`%',
    'GJ^DwYmon+dY;rVNH7Ney7(KTIfW(NCc-DL*Qb?f|`Y=&A<}fD}ZWgxl<_|AYe9C;A|eAqO<>$L;PeI0*zp+AC!Yc-q^)^dXdZpLn0M#N*B^^JY*3Fi|<#C<TwD<X&9p',
    'ur()UXH-;T*hYW`lE_TUik>xhQiti-?k!@VIgTNL)=nbBlI;fB*MBal+>BEE|zHRKF@PY@09X%+#@Ij&C2URB=M(73*3O|BScp-%Pava}ulc9v>*4z6GCv@Wom3k(358',
    'm#-IkxcKQl6~JWmHK`-XWsUl~(O|!sL%5nov$v`V*}nLJP&GS(Kj}EviJfT3Zy#UU7~(chk@<9SyDh&NPp<cYAb8I@ad*LK|B|RjsHur<IWy8}17!-K`+$%d4S^XVO;S',
    'geaew1DX(ROV+mv;<2g1vAHjZ{UGsP;;byvM+fuycmHMP6Z=94np**#@sN)g76$I=tN`|H3ktg#z?0xvsmoJd;wX<YrG;`RsVwZ2?Cgb*QWb=Hi`Y{cBXRf^A*jnom3|',
    'X}mEUSSrG+Iotg`Up=IBZt^J@u;oIh?u=CfN{gM+al0RJ)si7)nSEb|{X{WuWYt$s^v?RER0{<V7tx9b8H3gd~?)kcSFsfQNtYRbr4kCfG8EqSSECw^u`E@~(+`bY^{7',
    'y#8+K|_v?-<82r{EP)b^QesW%v&R*`d{p_(!j$B452$r$hgK`wTCg9t~AuJE^P~-H5pRe5YF`;STmGtE*;?MSD`UbTVXmyaK$;Woz7X3Qn&*_0|yT+0`S|+0jXkm?#CO',
    '7I?+ohjoeC`rv-5~4d6)X<||B22mMyREj~NEe*KHC*tz;!(SQ8)@5JYw>o<P^97-H^5M_u>nrprj=To)=BB~2hqQ~+c=+(dKJ{H}t{#o~t*u8%9?>b`b^Q%7>JJ)aiO{',
    'd-zTi36@9E&7`!+P}f?`PsHzJBvNF-@<2o`{p{H-AG3m&8{;yZWU_uD(pf^Yd6tuV4QX|9$gc#P$OP*OtX06pnCiXQT8a906WiqbQ@r1ImzpOISfa%R%>OiaU3hWpHjo',
    '_G7cTbA^UUhVrDuhr|pn$u9-85Cy;?Fr!j9karOeKJDz+NE86d!wZG*O|khD&e{AalM$|1ul=y|{hEHx>)8J6u(bmZNyp)U!ein?60m5xWi9&}er3^)O%hY$rbQ;;u!#',
    'acDCGv#Xm_^0q;3FZ&*9oKD3d{SXcI+;irtHT7}?=8Jv$pkk8RR38zz_Wo(^TM=7IGax}ko;0rGax?9QS`id5XacUuZFGd^%AhQyoP>ewYHHnrQ6Ge$GI_aaR|dVWr@l',
    'Dhc1A@ab_LfK7^?c5AfO-<1IjH1h``q&bwxg}=DQ8G4~SV*+K%aN%R2ARb~?R?R7Je$raFHiJpFq-8Uk}Yo_OApS1MfGWpq^ZD>snt}PwhEy@cLQ<d+#0S{p=PYK1wHM',
    'e#vqNdbEO#Iny?J<#4}OKl|dt5QY63kHQ~Zr^{!|$1vnUTB=415iyMCuh}~AV^{Cxziid6VU-qxx{2KVIc)WN0`hRSRc5nZ7ol?Lq&wnp_fF^R8uTEhuoiGhKL9SZBW}',
    'DH5NlL-31Af8jH&K<V2j+}a*$!}%SrQB5{TpU}CDM>93KfNf1rkq*08x~77Rox>$1u$<^v=Q1@Zm|1FV)J>aKDY~zT&o=_RGz$94G<k!9_P!jLO7?S!r>h3+-~~p<~5L',
    '$OSK?mPlUL(nfVFz`zcx6M8QCGc*2Nr<onlrHQqu?oAQsDj20_Yj;?T8=Qar`%nz7{u^K;1&*-&pdp@LeVK~!^_zbmi*pi9SU@2W1U3Zh&O27-Oea?21QaC;cbu*oafW',
    '0<sqkEkX$R&53XtK?DHooK?6N{DXx{b0l4UY}hhEzlT=yC}A?EZ|;24+q)DYfRGL4{n!P4|(1skHvoTiO>HfC;Pi##yl^B9!uY;b-d);IwnGT$Vkq;2Stano?35zFpWM',
    'r;8?c%gH1q9t9icuuESl2TI{?{#O36WQ@HxEbt}<WjPd3EDwCWQCK-=;FY}v&>U!IGqWS$}7Ch*3`S#um9H}Na#NiyH`I|67?1c>!2cD{k7=#_CU}EW$|GL{`ZH!uZz2',
    '%h}L0$@9x9S&JMZ`KEL|Oo&X`Uy$wQt57Yx^1P*<)7Wl|D<{sBQkc3#&+A{c=|BAP83QbC`<rEt^r@K3F15x$8yLa!>+y&0P@VRrRr|{Ok<WqQAa_gtirg#m=Yhvvan^',
    'Bo{@RBlmlvI)nS9fLovPSVcVCt^>Oo44xZA!<pA^fv-)6RcEwpnIiAXXKdN<CRLom0jgh|H^W$ZwY3i7DBHbtgW_hIi9TKBqsn8hJgHf`$h9hiP`$(GjH3wX~L!vA!u;',
    'wEv+@u8nfFn`e7XciC`ujCWM>815!BS!GlTCCtmzYdw)V1H~axo*GQ}!dWAjAEueeXW0w1d~%wN!0J}=rvXas`-z<mO-@vYO*zD6AJb~Kfi$ogSHmPJaxda7dOUOK$LA',
    '1!uXe8JvUiQrv|81>%h?`=Uz5D(;z#Sv>TJ}}5~wF=^NRJ6qsj7Do_&%JWn}~13<~B;hnINLsv#n)jTT=ev0JY^E1Y>@38C)(xm2-q>P4Vq>nP2d+kP&L8BTLfOJvnM+',
    'g;<al3t|_;J)NDx-h=eC{uTTbR&-Yb9<uEcY*Igf4QCA&5k(Leeh44P)cU!iQmNuluPsO{MoL<lrXg{<Gy{|r4=_XLW#}1An#d;5#)>-1p=4ai@&k#hMql4H<c-O?WP4',
    '~iPyk^d9&1?X7R@YEH~`Gx7=uT2dbtNr#*Dno!J$&K1(!Qu?2*pom~C5$ezS1sx~J*+d-S?)&FdYum1Atmtt~${pME#0ssDWEC$!Fe>D^5SHDTl#o!NLN_(h^4Si;Dyt',
    '$D|y>M<j@S|Ruu8O5~I}nDeUx+Oeqv5!JWB}agLPg-rbUh0zT*3^#tbE}f69rH)n^t&wO1>!vT$8vkdKKqW6Z|ZLQYebZNs8qk7%JY%qQ1EjjMi^Zjpk(yTt%RvJWo4L',
    '5bAAJ15)Yv())q-oLkbfeAi1Uiq96l<(pl;Q{zfQ<RS3S@SB4M3sP(`$^Ju3H;W;`B|vLu|GE#h9O@~wfR}S$>ei8ui!%FLgQ{*@2M1p~-Dy2&@0cMifZPS58&I2WP$u',
    'QeHIc1v0a|bGaTPjLjO)6mBY0zYVV`!$?bhQ?w|a#N)4N{*h$N=<N@9ACOJem|0?D_J>lI%S-@W?R9Z<Kw{@wMP{{Sj?|N8aM_oP1lc<<^bUD2n1Z&bhW%m3U*N7ygK=',
    'hv@)(--}(f46cQ1zS{T*cL_?s@NVHzBx^M5i7tQ^)c<E1?srPs@|Jc?zWlV!23L%T(fgOCfM0irntdE{d~n<@P#URwU(*$-3k?xZQ{Pd;A<J`@nQk7#7(-`Cs-7li*iy',
    '?I$Gpxn_H+<SB#5hUS;HsNL0AP(aI{a6D_OFJD}X?jtYJQIj*HkMVo<yf+WdL&#(SFbTtLR?5E;6{D_sPHn{o)Ra)^cHZ^YVnfXV7*lGRKFT~DXi&K+Wj&$HV#6!sJSH',
    'E4?Bk8Vq9F9)3Z{{3+?8`Mm%I-y{^_wogU>i65&-R7+ei3$QdBNmIX53@t?L|*k(SxC@%Pg?0o6bDzy38RXv*%>ezHVJ1woL4H+Ydh!ZrK#;WndMcxvY>Kr3KlG94zda',
    'YVi^TUdQTQD8yzNjDQ274|b#z)`&2<P$qUK&yBLND~WwFI~jp!91}@nDD><^CH7v%XkLaCFFx`n8@gwr8j^wq%3&L8b#3b#gsw5Y{Mr_0b@s&NVr406wz#yEWyDhJfYv',
    '8prn29utRVL4dPmZx%r&v)hssjE_@xq7xyLgakSfwu!B+A{Z{9ElqorJe!V_CxzjEc@#?l$I+ymE^xhhv(u2qTU+dfyTKQG<11;0(4<Z$S0nL<hxZW{`EMdd3-)omUA_',
    'dThvv9l7MeDqPh#1cx4j$$kG0io7nS_NTUe`3{lDx1x^_nnNuKz_Q6&%qr66Gk|=D7MjTzc9pnr2qw;rjGnm!sM7Y%Df~FzqC@0_+aVpZXqw3j~aUC7CzTO2yCn{2F@a',
    'Xel@+(pJ9en!PaCeU-eGZx?_3bk&8zK+o%d&3^)O>%9yTD%mxmsLYBq@_>NM=qw$8Lo$*=_#Xn;PKs2kMfDt%`8k!pr15eIeZ1PKkF%Nt-RV_3pR+pc=t>9jT^12T&(c',
    'N0g92~27$Ra72ml{9h+$)==1LWK4DpjS(y=Y#p&A5DeR-ijgDm^X#+TX!$A!I9u9|0lnwbQ&*(hK}sU!Jj{rcO|YWpkXD=VQ0kJ#6jld?9vQ`}=K`Sz_yPd+Ss2aId%9',
    '>eqZ8Vf9my0K_01Hm%)$K>`rh?^3b?ENpxF2QA5_&`1$YVeiwW?bc544EIT56F+YlPlKdaH-|veA>(q-0ku%+JcY7$FEoftK*~(u78NX-mf{9>fIL63@0tKKl4*Fi5~>',
    'aR$ZYu==S9PDyh)?~@!P0gpsf7cn9EP1HdUf_RVrD}93_iGfYGQ73{8A+X->_#lf2|K=2C%|)*$bok;sTDqmsO>GPia0=Ud|O)lYWeufOVo68HM&9r37h{pP=l?xVvmu',
    'Kq<=JfKkQtv~$zTZG%SMxz504wh@R&XQh=%G8ked{vAW^vSW`Yu=I-!op3k60U?;mN*{L1xw6w!KF-DM<GD+5=tqFMlaE^hg6!%LWUQ9Sb>pJBye9eq#w0~An|=|m1?#',
    'C9={H}=UQE1Nq`Q>vAPybSD+M}hURWYB^Tt9S5_U|vEwB2(FE}KNDa_YnWz<fCjqTEu!&$5GNubzWkUN@L#VWr>ZoX)O?JaeiKc3j-=sV`K@3i{J#)KNT{f~^Rcc_BM$',
    '}0O!TBKcig4*_U!75uOmA~n1a|Vq&64<sv&hTfr^okh^QrVA-(*O3#j>i^Qpb;*HKRJI2hYz<Kes8L9^F3{I<TrVT>GJ|h8oJ5X5R^EJ4!JCVUsz-`vA1$>4gRA52qL3',
    '38+e4hw*JFaX*r&r<LaykFs<&v0xp`D)6$n?Bz-+XO!!|Xc8+W@d=if1ED5f>dZ^O_9y5!HIrn3jkTkY`U6cIDxk=<a2ThP6n^Zqg~fg_9m%Sjp+sdQ@oFqf2b^K;ERf',
    'k&T8(f&KQXa#Ou;@I5$)sNSNBeyhG?-Y#Mdt>$>rN2m$pHoIfPiy7D~os7g@0r<|4vn{_~<y<tAr0c8*Uu=^QCiu0_FIl9zeM4YLlW>EQ$v-mNf?)@+-Pg(5w)y7gQ%9',
    'A3&>UiR%SLKc2vD^`Us<D66XZ&+Ujm>ui_^~qs*%pAT6?2BT2H5#<Ir~NPX+mgDd6<2}A5}W3yx=~!Ou)rATUf}g{22FmNPe$={t=6dVMer90;0xKIi%c!TaGUx9Kbiy',
    'sN8<z?FVML1Nx5&@n!7$9x_kYnd?&765?)+^Gg$?7zt!vSw!4&lis4|_ovEFyGFc&#0kZX54e(^I_vsdN-|qPXnB)`hG=RJzs5@UpLPsW-P4g%5^c;~{_q+7G*F3<Hxo',
    'ucGIDDx7BByliIN-2+P9@<2QZK`L<zmT;%LfKzf>?K72JeFI7OeYi(6$WLZs=0t%<U46#<%Z~QSWp}Z%T<|?yqrW6hy^v-NW4nM5aYl%9O<Dy#AaFpH!HllT2}14e{~)',
    'w^=bcE7}Yu)<g|*iw;{4_C9ZycKAtUcelol=B{P<u}3aAM@m*}e#^lfHg)-KsJ0l}dxFm4aqkG7#TA!?uKEz07lJH2znwaL`4*Zweyc8(2~W%@x=$#(Em!&A4UAX5>&6',
    '4<#p+loZA>gxxqZ}zUAbi>By~%)`skzel?Bl$O3<pfDx$3=axmSzOxv{YlB>uLInSG}Ydbop0e)SJti)ZMLHnt?G<_?H^*v;;v*g`(NHtbpF0WW1o}irx{Rvp*CX!xsl',
    'V9AaAZ=2Y6|&q=3N=hiW^(B^#Rr%Alle2ZI7^<-_|6~Mc{}uTK}I77A=tJut<^KUmVz}6tXn8-hHCy<^1-G2`Uh#8tkwQ3sntEeZkun`1cIE!2z)f`g)jXaYEt}ME_Ag',
    'tL#^|!n5VWZQ}z-WYwz4qx|_Of5Ap;D^fX2P{OZ@3UO60#{QAw$+<>yLeuhTyllc1e|DM7R%${-m=0BoU{O|A@<<-wqF}Qy7cOhEHSL|C&h0M1LV~=lA#g<BfdqW~zk4',
    'L)vtdIiNzd=@!2iFTxT&aj;{KhiimfU`R*EG1dO@(W32)b(JCFOI^I=49{_^T+F@U5oBbq~e&nIiYSr^%HY_~@&@y!t7|^8RLDbRT0h?{QN+qCDxmooCl?{$?PiSHDfp',
    'O>T`Ba>M>=AQa=_9S;A#{_;Y+g0FrC1UAOV!fE#P@2}tdE&SZi(&3E6kHX^E`Fb6Z#a^M6vKZY$Cf_^v@3_uKJIuDYKj4ePjTf<eX5Tw^R!W0$=PT8M4%t77LG16A^Vh',
    'v@Qjz(0L6q;jC}cT3d57(NN6acXja70OB{Q*4&@USqgB+c3<~qE8b1?~XtohL1>fQr_<#KnUP?xNd{5a0Jw=9w={HLi1U!?KS)OZ}nuaLpPKAN$ZM=9=eQvyI$oXiIq=',
    'G8`z66)5nmTNj@AH4Lu`3a57F9MZ_Q0-SBEa6QbS}*5*(bz?WBRH)V5(_)&h^2wm4p6=!A8}Pi;;`hp6xG>$)b5LW9Jwp6=KBf%Yjr!HHB&)psxWTG{z-=1Pq3oEZRi}',
    ')o+NIty+EY&8(8S{qo68;T_VXLkP#IRC0-R#c^&7jl~fDLBCF`KA`m7Px`+qyltWq5(F<9_^scO+1JabNTO!EcBV#(L@**ZxBa-H>0O<h4Ntg`)M|V}VQi5n5;XIe$jp',
    'H*87_&<{Qr#Wa_X5hGNU&%c=OQzj%4JOw6`54fW5_R2W?<(yDSmHZWYdIPQBV|O9CLD}FRh>`yEq@Ga=^|oyRQ>wwd!P?E-oKW#V$gW%M!53a6#^CIp$GK)gnTJA}ny6',
    'MYcgvqoicyPC|-<+Rw5UllsCfnI(&(Xj~Pd<2C~>{&nmZ+VY~W_;ZgVSI1$gI*K$n+S;j0M6x3b<I^fda3E`>4QDc!7VU{jw3d5b3Z5;y_=1~VTrY@WVcJSzCaQ1Q%gO',
    '1AI&%KSNMj>RInti|zDhvd^u$3b-^|7G%(vwQ>?nDvY*FfFqrR%InH5q{<g?Lq!5spFoI+Hn6@<&(Y|=FXAiDd<n<cThL^kgI0V{yEph(MWsw#M&cY==DmofQR-bq8Kb',
    '!lgQ)0EQ;JC$Nff~W0-wg<ALrA20i&D9V#<uuFb$<98qIMa><v|&TA{6zs;b$3CiyOOH}OT~SZT(MocDrn_B0q<sjHBlAtU#wqks>AEB_R7RBUiiDlX?<Z8#zlN!t@LF',
    '%pw>>YBA3gqD-@&u=POnfJuXDfHIqP)O)+d4BwH?igd4<8(CnnEN;6J`2&{C)nHrx01@5*SaB3$}CTH3frD5GAhsaIw-Bst7!}S#-&#j^XzHFewr72rC3kFA8GH8&Hp!',
    'zvh`$l(6$@_hAMM-CJ)`e(pIm)HeH|8AEy`o^FVW_*2*_u`ra<K}^l(v={5ZRlp6Zv-(`IE+5n4}eT+Tp<#r?cy-Sh+|HBK$Dn0+Jdl#S9~=i3%20ZAubm6a$0xWX=5S',
    '!=KIF{KN?X)(RtSuFfeYtCJy-!+Tl87bvi{8?K@}?WrmoC>yC1QUcMXt#~$z@|;RkLRVvsa1TT)F*gYC!^p_$c|?WLLaTWDi<rtWqJVRkDqik)xxX;y@@TWc07ikn(o?',
    'Kks_^fmZ(oxkZ#hkqt75WWI#{uCzU=a+Tt3g0$(c(nEs*Q$A3l9p;$USCjRVw!ef1RNs4Slb??aqb7}7T<<b$G?;NCN0ok16J#RkqL0<x*ySgX)cHJpOEayGQ@S0zj(=',
    '%LELM8z3OHzn(>%LF3L!3MI&thlp5u9#~5h_rurEK9_0Y)FErS1I>Yj1MoN0Ab=|tbr&m)&QFU3fJ2~3h-04c|dY51K6z!WI?(#NIj_t<F0X(;mlXvTvDUj)|KSN2Yks',
    'g_1XPvO`Ni+(8<g@mn24~T2FapV-<+23)_?`U%milQlk~6E<%@i$#`?>lFBGt6D((Y)r$2?S1HI8h@==g$OzgjFH*6<Jk({Xp-gQjXa!*&)`0(81v5#Hly#H>v2`8|o;',
    '%hxx=8LAiX4@;tQ_)^nqxzj$yPy=ON&VA7&}sGK&k#n;<+r``<<zfws!m;RLCV2NLP1!8_n@{dSgxMjl_rGF<NhlaVpJ`QU~au)0&@nc3FjSNp()I?hUGBL5oxh<gz;8',
    'O&Z{>^uLlz<7MifcWK<qY_(YXt7gJW>Vl}@RosL&ieQNvIDcPCjbzcQWgcKH-7cZvNb=+x4CP0<u6$Hh72GfvF+cVMs_hcx$-7~C8<pwy>W~e?Z8V}O$48f`L$ZMk$Z`',
    'yse0Nad#^A*|?xdt_PAdBS4);gx4wkDNZ+~%9?f7}M0$3<){I1%cx)r)WuUn)K-l+363i&7{<=;*h)NA~fiXe11h(?}g&aQXir<|7;YB*osvK~FBBvq-Gqcj9be&CCP>',
    'hZgUB*pAoSSk={qRX(B*Jo9bn)0l!y!C2|6}~BQmf8nSl0=<j(lvtoa25lf#sz;!o+;WC(hkQRR#k)3?<*_82@RA}2Tng!5d#=J;y-lbUkaZvnaI+K-i<T&s+uM1Zj{Y',
    'eeJ#1^s=RK8JhK>RqwX~rLa+xYT-+}j*h#*YzChP==oF8|Ksu*q>%>6FtU7p-o*KfUCuU(*%7Ew51)4XGYGxg3jhaMe&B`ZZ<>m{@vdV5+$xV--*JEe#=!xy|C@GBxP3',
    'EA9<tpc|IJvND&~K?Jlh<}K3I`E|5xb>zpZVtHl}hQ@yH8ufQH<|e?i<&Q&$6<#5*2s4YGCK)@?#`q8P}Q<Z&AYX9Pc!DYywuL!J<7#x+%}6L&8n<<>E>c6U~e{wuyak',
    ';uHLrfm5N(2~<$S{`kkn08d|+o`+<b;rC_aWi((X2-bYy)X^=qQ4kBofDM^LT~dxjAC-JaMNFtGRcs@fguZ|RnOJ^(X<Cy*y33_6(&@S==~)LPN?AjfMh|x2*>>H(wyI',
    '9(YV_$_jARHZ%LGk5H-$BfR+#yj)R;L918d>@!aOlzhZMe46D5mr&S=q%UfOTvPbWY0ykHx7yB*g}@A8tWRp%|I)>r1PaI4*|E#7a;DX=+B{HASIDt6f1RA)cmRN`CF6',
    'n9H&XusEP*A_(xNxhu&@HfSIj9OVd0N&&nJE@YEw1QH2)xfJ0tV?H0J3jnhrMAk+7%uaF>yp}KmC)U7_WzeG#uzNfVNOPd<&PggD-)Gw2Jh?SVK`~scm)6Kd7GVpJp86',
    'a7G=?N2+<O8TZg%-6ro_gC(yWK#~7+@jp$sLW;kvX=VBP=RD#E|0T)6V7u?iXlq>Puy~W`bjIX-VLD|G-7;?$yKp^(v^E}egYAV+#W#`ao77=A0n*IpyW!$@m3WiwQLL',
    'nI>U+E;|I-SYc?BeRzfGB9<6ru-l4%A#L1G+rVUrjUMb{%}5zuon3b~VWXip7bl-l(hK1pUHGQx1$b-<)Eh!2ZO)J+<OqN-tDy7iE>t+`{dsGFVtJmmj>#6e#lBX5$3~',
    'wNb(>wSc=pQdUw*(lFe5PF@lBZ>x~IRm@$lH$k_#$z3vy!Y{3uI^pE5q+?PRa6pb?R25ad9XG;FWxN^Z7EZk}mMZV9qu*uzILv9aug}EWR@>HN>k9ziT-|M89y`~se{~',
    '_Iz$G|-_B_3Q{SN~%#)7`*SHDQaix}VWC8n=__SH{ODLB7={o4tMNY`)vIab+w{h#7uA@4;6&fUu1H@B=R^=%P|Qz=kk|NQ#RFDGIIV1k%GyMFy86)pak;_Uj(Z)40VZ',
    'LgIRy6wp#JTFq|P<Pj|NXhrhNDb<$>U@RrlB|H%l4iO-L|Mi1_5TM@O9KQH0000800A|fU9H^<%m6$90C4F504M+e07-6iWpZ$AWq4mrMN?l!MK5!5V=r)FXJvCQLT_z',
    'DZ*FF3XD(`Uc<p`ta~sKZ;P3h?T0F%75(50*53WQONJ0`L5~N9RwR>8fGz5mkSilTCGayC7s9N7vl8SvPdt+a6aqh~y_BqbR_IVwr$``V7t_nB%e{lbS%b#%Xz3!gr?&',
    '$$Qt=4g>PPHomgP#6){rdI$eqOg1gfZK5on}1E2CN^s`>_+d)A*@&bmTT;He^R(&}D@X8x`KT;qiB<aosubj-kEYs2m3U*bU3ApsTj8hGB5J<sQLE>uvWW4E#OsxDDU#',
    'dL8!<qrgv|Zv?0CW!GswbB<vyTh5sqM$>HHjbqP0j^^Q`a{@oSh0mO@*`8((L)XWDp@-(PbuVmoTxhlyJcmcUK6KXULl2G6iQ4n{%{ha9J^vYVBKmi;iQ~geVB*uP+Hu',
    '2}_W}=tPRk8<dM-4;nRNoEHO*>g?#|H>{R`u`oz5Oi4f=#1-EckuNT=WQT5j0@9)NB;Xt|yBz(4Yi_v0XR5&WTZdJuFsqp0sjNe`9EOoR<)%s0~RYU}lNCv2rJGz0j-c',
    'l|h;X~BvQ1Ne1Dv{JXEn|4{<-BgEkdfp8E+T_3XJb3R0e2HS#5<uWDuE93-d+ZJ?_5eUV=L~-;u{$elaDy@a#$hKogciPg%GTgx@zEdd@6;<%90JU|qq8EmWPCRDV3}b',
    '@?sJ@@+p5OP^xg)bS+P`!gU$V&eR{E2nx@zI4Ev!Idx5_!X8=D9r<vdHbf(#S=`n&gKI^&5tl;!|9j{5PXTAbxS75`^8_87rVFzY<u(wrd!luRU&f!<!6u|c)E<$P8LF',
    '~B$z-acn0BO;@)^YJ$vEUS_Ew-w(L-z=pLf6S72}5}NRN2@kw+21G61u&P({zh7kN#7&{2!h2*JjJFKPf++0sJaFDU^m!4hiNJoc&YmGMU6-&^oKY0$sng-u61JA`X^L',
    'qzMauR!qN#ZZ|k_`GZr>he=f;H*R=c7fx`oNV|xj2;Gz5nF0z}Nokrb%+Aijt3yDH8#iWV*qw?0VC%UG+jzTP-QHYhjq2J~jqU9`yk;+aBRJ$5&SA&h3r-Oc2h0bMPP3',
    'NVi`(#EcAD{(wyJ*9#nS{2kDN{fgv-Fxfk3Cde#ZrZ!M`*BaR4KI9Adxe_&yzV_jwFpu13+>Js@~JpqafEV8C7Px!d9xDjxwE`f>~erwycF^Vo;83k1ZAww$k>A-$lMa',
    'd3RxaUa5-HQ|uTH|6&&*FTPdymcMF?{xOh{3b3b3OXn5Ha%Jkx_dCeE|TIqHu{2_oZ@cKeC8tVnPB<)*MVjR9oO-T2*S#fCvMZ<<Bb&D4{4}%$8UK!OXw(_*lLCU8m(5',
    '20Humv>~;ahbX4(k1y1vB9k-c@b4(+xOOl0iC=}qNhh7&j@JnBk&FEzhNsIC7=EmC2c1f8YqCfm90CLBi?rNpwHoXYWKXp|Q%?oJ<@OK;rooGwKNdOF{ruD780gz5xt}',
    '+QgxIGY=@LdJ99_fpIj6V+m8JAgce5-U=FS_q^h_qtEZCG6BIUU4TzO?(*t+j&M{4QK<`OWXv_8MCAy`atVoA2%1*IEnQh8Or6DiIu(wE5<}`p#ZWc>@T(cjURPyPn%=',
    'MerK12+mo>i|Ahk12?>*Bi^V4khMJrz&(1L_6$G=oRBl8wmY2`+#wDJA-3fI0mXUq@*8aH>f$dp+1xT~TwVN<ee(X*#b5cytb29w0~Yen2b;{lI{!_dx`Y;=etdQDqb4',
    'IF9$#Jjlx?iB=H;(g^XlS%u+HTNtoBx;R^Ldb^vH{9&wGG_c=&<JZYEzJ^Ak&)SCP}K+iWgHm<nEu9E7~j0zb<z^-sQYb^fC+JA}Ujn)P>KriU<LcI-I;Yk5}}f8w)eZ',
    '4ajQ!!!KlTYSdY_D|SX`)8~jT%G?~tfSe!I{$eWx=z?XaS8AX+B=fiX_=B}1Anx|72~k)62`)X%rE6fN*|AtrCgo=t<PGQe-8`ba7Gw%lwl|E@ssx*THE>0V?iu$@EN6',
    'e2ed*VvG|okbA`>~mz&~j;>Q#(5bS-xtI&=6p-&tGO{wDooeNIa@K6^HgAmxd@*xu+q7Lj;`L)^EnWb44hmIe4$WN4;K_>_!MmWyrh6k=BI{E|b>9`CWLg;i_<=5f$xm',
    'nnN6E|Fj=V_;}&GIf>yrOtNc+QP}di}81aVPC2eKohGm^25IF<2NxFx1lQ%;KyB0zG<lmLA1$8}bKpv*zS2uvU9^x`)sicD;~v-6=1oA9;ht*(^}RPOBXTJ*Vl#XJwqG',
    'T;c0{j>kY$fFc1cE+}_l8_=}lHVC7(39Fd}=auU~qRJbR`-D#5P809uoe!W}1^9P&XS3cY0JW0Oc`pVpVO)vRvj1r!KBYI<jqEu~rl8XaIB~RCf!;-W^Y)53tGDBjH9J',
    'le)!{a~GaxVy<&TUFW`3Wo?`$Dmyzc?hf~a-Iz66q47}o>#`!mC&<?XnobTrjFD=)C#bJ#`Ya5$X~YY9HR49w$HIuLZw@=nwqjymph;uoTF6F}gG?AYm*=ciZ{pLJlW1',
    '7P%9coU;Uxy+v48t}9J`)q!3*n9qz4Toy?uoi-86S-pG2UaT`VyTEW0HqZt3~7V9gEut_w<^G=%=)k&$G}Gf{yMVOcLp4F^qskxQvT9VT_YVDj-rU&{9Mw*(>5%fodW#',
    '2ae20~G__(34C_gIg^Ar(L}wOxUjqouy)tAoD}ZXZRdHMUacC}QhOb8-4Y`ur5e%iy9p*N*a(f0J8{KGM%=ZRQ0W0Pi;0LS<j%}ajPiuZOH`{yum>t1kD<8rIj;Pao20',
    'L6n1)?6Zs0}RNv$CWS?AE}Tz2I(EH6ptNXMbMMC;1G4EvSpyY+)7;W~NiZi&d54s(p$_N|#C_YmX_-Q~ODYoaiQP0=;Nm44)2H1{s!YC^lmx_@@ZE-M|kd%oh`wM{d{S',
    'a8J>4es)&hhAA;}LYu6^4$_;J&mi_<JhbUe0I1t>d?E$J@Nauj1Y>XoM6(};C<(X{zk!#lpq8oy2d#5fDP&L4^GF~L2+q%#a$hMo(?SAV?FM@V9!o@&$T>H)vRB*Qd9$',
    '{`{`uEzuU6e)JN2!%t@u7r_zLr?OCgXuVT5>k3o5rMf0CVaiWrO8i4(0Dn9~^AC$96~Dn&Fm&S?3S!1IfRX;vs%cfy!{vd*cMb+~Ph-PST2(W8B?8OYK-hfMzF23x;ht',
    '>2S-_2y>nVPQPr(?bx1I4OQ3fs_Cp!u*7Q$pr~6ViKZ$_U`v^)t~+GpC@e;Av6!rige6BZ#%sn>M~JCMxCP+lT8s>KWrs<yO%W0Tt>9sXYSdZ0rdiN->nZP007^rd0hW',
    '?wSG|DV%ybSfPvZzEjXQ=_1Kq6#=1>C!8JA|nUj7v7Dk?i<oL>S0UNr7yJ<{BT~xjH(9%F#<mgr9sS|Lu_AN5m9OP`~bY`d90bVD2=}UeCRhf6D_?M}a`*0#aF^zpSE;',
    'C?eZwf^pu{mM4_;kJ9KfAhk&u6IGVkEB5u)P4-WD;v{<pD23dF)mW<W}GDNf9O#H7vS1|EE-Fet!8YXBs5s^Phmgg)(Q4M7(DpuD;jB3x{>C&Oh|v6Ta}*O_E?y=U;hR',
    '(%EnQPaK}H0dr0rFV0bq6|IW_x<h>GksAWf%!Zb(n@-$pv!WY@L0G~;&_uw$!kKoX$T=n*PXW62gP6(w80tV+*zdUZo`=~3nqh=ev`)^#EBq`dM`bSmqDXFuMDj~JS%O',
    '2~*sIp}@7DI%-oaMQ&I5i?$afF6{1>@c#8CgD=m0tap#?&dHUH(KeB6B2zPk9fCsf0$Ul`Irr(Wp3ER^BBq3-Hs;!7grt9)IStKiRHu^|ip=~cWQ_G*ny*b5-4BXPxgI',
    'ZRANfo_@rPky^;Qds+al9eS?{y)2V`3pZ0Hg<53J0&9e3Hd-t0YSs$q1xko$@=};`U7@%XK%a8<$no7#$mcq7><{w2C0-fRuVP!8bj9dBD7$%?hFk5HsGLUjWE^DLrs9',
    'gtBKjg^EpkDvq^e6(j6M!dObI6I+2@E8Hi~wOVti+(5=BJJ&TI7Ce|BR4I56okqUPzWfhOK_mpN!vjvpJY@+!HXcE>+JF$?)XSGx9_+A$$7Xgbnm6g(AfKjX8Cpnqxm`',
    'H#sOep57&2G=Myp#0z+cR-%<wiy?G{4L?+^89PJrd+5Q3&ZwO;$a?x2tQ2q#e(9%h0Ub1C%-~KLWlGG3=HpMtFX+(+6}a7I0n(%t?1s$m1(t<2$Y#`Z<CgpUSf{+<)9?',
    'O^Vg}m-4v&&_V?#pD!Ybp%PQimM&tE+>#Mmv@R9lh41Zf+~zJUvxh<WOdRj)@9lsKMoJ$rh1~V0&0z7P8Xou_z^7!Tfi@i?{)KvZ3pbs6dCXZZk5o^WP^zhwhwF{Kta5',
    'BH*(%4QB%-3k%M>M3d9@%BFYQ-io$U%%B<T&e=Y%o(42-=*mDMjHs==%Aa;6*m?KKAJHE>Kc4;|&%!}Sc->-d(S{Pict5$)R3I@sCH%n7?1sXZ_n<V@Ef$~w)?ImL_1T',
    '&^R5ZuB9Z=NkKjyiS?AM7M(uVR>xCkexW4zI$h28h>$J!uC5v{)BWucLqh5L<QZgB4hb*E3p$EyK#j&FPR`wuMXAT!=ze4Qgy-a1^t-r5+Az9<t`wDG7k*OY5AxR%!Z)',
    '}%~<xLwgd7@+4FtUKwItH+ttnblg;|>L4$K6!gdJLCt-|cM&B0rk*Ckxiid~X+UH*N;gc^n-c~zI#XB7ZbNkpiXuzDF;Pljf6cxCIO*YMyxxKILy!8b6S+(m_6`tXzO#',
    '3D0!VK%GL3?c6)<9_e6T?k9quuKIgU$LqE+zz=Md2tqB_}(z@~=Pm?%$xFAR{M@;x1=OOSfnE3z;*hjA!(zfET;{FF#=0j_0$Te%$NFta#V+y{PTBMs_W^d!y?Vqo!6q',
    '`|p3mJKprE-!&&}qET>?Zm$8M>}vM=hh?--iWR-UG6WLC8ovJ*|M!1?o9#KLOqwuQ5q=rD2=qny?ezJ%z-{!!2_J&+`#)veUd@Ud0YiZw4^Z0C4MTz^YCDz%Us`5&gAl',
    '|8bdA*r{P-55u7HK5%oQ-WskvI{+?SR2B9pByCK5Y#8ah2eaWib0xk<2!`qlaWIbd6t?=m>ITxc$@fZSZ)sO_O&&cn^EjrHo@2742lz?N%^)Fq~TnpL#0hoksOd1LT3X',
    '52CGp}2d>onu4YpxF^^jOk<+@vrow*gHBaAG-0W>-u>eQD+_J(Cv)mVFX*bs9J3D<b1d=oBc2fU@3uzk4KG-!+UgkMz$ec9H|zY=)`>(Jf9ldK9?66`zDPcUPQ$3BI#?',
    '1{0cdT4#&?|;bw@L(Y-hgW~MYjhpHB!i4d3Df_La?8U1|Vuc^@;&5YiR?aLoA|M=?sr+wzPz01GzfvR0yd>go(tBd!6L^Rvp)x|gZtabT;Cw#G<wJ-kxetCZRVUt|PzU',
    '8+|Bam%|ux-RFM!Y+bAIO|>;1*}|Pnb=gr}1$kad$lLuP`;K4ok6l0zsN-v@ieBKVHri%FKh3&tvlw;`fo;n=&|VI5J56$br_vX{*l2WBF`#$pCBOghAFrfl={Lkz6)m',
    'CVi1)KC$L$9CvD?pBjOrSvhC2->yMNvp3TyEU*v>>xJ>+Bu{MU7fA3Zq@Yc)EWrO>|GZC)Uy6>6r<(7&#LDZCR26M?Px$fZdmTzEZgNe2)X7OoglD8nNvefmQfDdU$vI',
    'QuZ953fezctFeH@TSQFd}3f0;Om%lfThBxh04d-{Eeajf{}#xh%bYqwmwHu4>%Q5Y|db4n=3ZyVuKb6iFw|Ge0y$oroQ-G<jA(AMX9IBU{ush!anaAE{<$o7QyD51C&5',
    'efHpXX?wPsZpr)GBD?N5;1bNelT9M1ft<&8izb$mFps8s#-t!&eg?x$u%Z64vEKmOz3f>cM0-fG4Wum*ah~N;wA2|-Fm6Q-ULqA7tSahVuzo>9T+pxbv)dujAGhy4#8l',
    'w4(}Rk7X~rSTkzH((HXDGFe%-ZAhdw|5s2$3)Y(my^3TD}Hut?;BlUG=fJz)3AalD8%x$s6T{buO_hBp9XYYQGHMs{v<ea#LJi>o%INB-3@W#kC8I5@IIh3DO&uQtinf',
    'isJhh34rPBX9dyrg^D-8P~P$=mMftpUBjodAdBTLX9z4TjkD9sb*p$D-U3Zt8!)=7whU-5udJJ4_Fs^r*W{PeicgwL>k}FTb(Q8uu^Xt>0(6_pi?Xrp~r^HmX~!xDQY`',
    '#31Qy$9Ik~^m)%c@!ZoAySI6D@xNI8-oe|K->kn-T&C!IJ7_r_9+io{34t}}@(9juze9wRM_@<%Wf6uMx$(a8V4@gDPKdF6wMhy&m;$=hY{I?*<&}Q=YQIHwR6>LhTZI',
    '*`MJJfQ4rgt^DwPV%(rNOTW9Sd&w9G;^3ejotz&{yJVh;8Q`p}m-0EAnnNau<loEA&z0EPVro4W;yM{SWkB3fpTvd!ZFZn!7>dV!aA_iA@H-zp@}dHi$j%Lmo1!Zg3t;',
    'Cq1$AH#oIcqiheoIGDO-!kSM=|D<+hUZG7p()&4Q-Iz~09ryvCuQdVaO-lN#sog^hH3D_N0s!64gQ}4pe8zSpjsBjXY~avP+gpae-mGCO8CoxGn3_qXT)Tu*%8`HU*1v',
    '5ojAUm&iYO=Yx!<-nmwYqJWkJHQ(2M`=v8~}Hv6#|<t2l7`#wg;8q`QziwI@pzI;zV`3^7>mml_6>+0gi$b--e71n4wXT*v8SC19B&b$P2c0eXW7-Yy!cp&4aAF~*J6&',
    '(g_i4U)EQT!PNZdRU((FEZv=EifGDh_hJ^?cZr@+|urdQ7D(<r0PaVG4m(81&Hk7?Q(Hu6kK~?I{i(=73`v)>l)<!t(P(ciwfLmru(}@IdI}=AWBPJ~nBWAH6<%(pIez',
    '<^+1>C6*hc$-6YP<(hA#q9iQGIKf=a(Czj@mNo5|&LU*eU6dnR!q`@Bb5s!yVDq!XnH5%TojAY?w74x&9H-ke?FDTDrlX%gj_X90!SHX%kr!d)tV5W=SB-%CD-1h7>cH',
    '+f{W#z|H^+e2Yr5q#_*um~9hAN7l)Hwr&D2Vx?GZcPAx6H_r*p%Z{8)|E7H+~I+qA{;VeQKg;0JOVj^Rv(@GpD^Ip9MN6%9XeB#f1C?oU7Nv*-OY6a%6@2o}K9x)J($f',
    '*jCO>~FwEW=I^-$Y~aC0v?%+V*)(l7_lLcv!V42y=GHrTaOVONgxF9i+AFVR%uVBR$pM<L(`4RE|N*Ng+vh5^}#k@<Rm1640r<$C1Qm0Bm?PjBIIuZ8s~^q!P`y6?v&d',
    'r3J8x?Y^P+)CN^tG$(NWXj$8EHr2e-FHoA!zc{^bsCcW%e`wnpC@NkCXbdHJGZYCZrM5iP{tZZt98&``B<rZpOo&V1UTfaL0VJX*SkrVlvvW{{GbclC5oJyooc}qHdqG',
    'vck((T;l8Jnb=>}yt9rBSRgcrVEk;G`B~KA$~jFjd=8;Am(tC>SD+yiwlCH_tydH_!j|>=FY$mL9EVZg+YO>DLokY+jpMsn$30J>!%?kn6G!L*0z*!>*pwPd0%=<+XFp',
    'cfydS$6G)WBY2ee3)eaKsimH2nx_2o{;GN2Pcf3#;xm_f=D8#>wXz$!z^o+)+@uT#cd6BW|7cXJ#@=TA9<(BTV_vKJ!S-5hZ)#=BJ#jmEjkc?eCylpvYf~$U4-M+C@(G',
    'Z2aSwO)9<0~u4ID0Y$Gm1I8@1i)USk`&A(vC(W;(i)d~*0An215uFOG-s_DjLS#8XfS7oHR)=dXj3B*spytX-Y|64j)4?v$>%WA&ZJ6Vb_oHd+pgH?Q5t`cA!3-K_6ps',
    'PNUrM{p5({@6aU^n)v0Im+9-+p23jZvv8UU0wV&u!*03=;yj~y)a_sO-dfI!Uz+x4JqmKi{K-@I0h93(>@tS=7&+GsA#u0jIgmA8#J|2E;B@dKl9lZkNPW@^QhKAeeL1',
    'Y3jUqfVsGa@@SQvN^M1!XSyL<c_gH)#i3ug{9c$b7l%D<nou72)l_&*e_b2UXeW%)>i*Y@0;t@CF_RiJ@wc7^bI-=d~mgsM{qxU!IgzD>Xm%(587kPDiS6t;zw>M%c`!',
    'yhx8`ZtHp{a`-?u2KbA9Hh&k{eUWWIB%4uCfC6Wl0QBg`sX>z2{wiNJhJFu_A2qU()9vv0nS~hrn9Gz0qc^tMecC;mOtcM`xu<r84#J;5?*wKhgE9SzcvqK%P@n={l_S',
    'D8VcrJS8<g)D&@qmLE5IZm6q&=5<jH6=|k4hZ0^Uh;vraLCw7~LarO(Q&6(NC1?4nO(91zjpbU##eZe;G-*-R*|2H5K|U{l)(klTIAQW)395Ni6gKW(esi0B@}14Ai+2',
    'y$1Ni5U>#PXUTxpDSJlb@sM}V4u6!t8ezk(LDY0-j8ZPAjEsxEmrKg%eJP(M1!&uL;fOlJ(xQ*>Y!faz=h0|BnBgRAqOHQ4sm#rHQ^ac8e|V^l<}sZJQ7aE`|)oL#>~o',
    '4cq}6}g5(SjE(}HN1dRugKV?armidqdxi0<*)Es$zn-P0J*T2m}9>t$5s`AnSE6~;0@g1GZQ*X{MoK3SGSkP*au;k%%UgmG9~jXzrI9A#5q&7M6l;q7ayb5dz0PW+yYT',
    '_jE-CRl6(~Qb~Vkgu#;zv+SBj>gSsuoZS;z0k*zw~@}hW}9l3F{UF~!*qlw6(9bvZOjvKqmvr%U5B&%p75}>2~jXrAGL<=HSXeOVhbq+-|#7?tEkF#d84VoNuEwX&{{E',
    'YPs*#pe|DpGv(!l2uWi%&OdTeU`w0l#v0^B%+e*28!FI(N%ywl9C~x4D}sy5-QXLb*>5$$iJCd@&VvA5)g1wd{SFP$s@Q|B*-8Pkn|d#TieGt>=xQm!%~QlaTO<qWu$B',
    'p(X~QR3HK&_@Zd<aM_d|M9-IA0TzPxX6>vVAVg$#5z2JJ-~9U58UI9?i{o|}oKiaT8fF107Q{va)6fZkl?j>q955s*Bwg8Zty7|P>Qo=m%&kJk$+OG9>yvX+UqXw6h`_',
    '~-AO!WwJN{b$D0cG6N3bI&-qpn)ky8}#VeQMG!J{^}sl+IYt+F@q8|=^J2WQe*xVruTy@wd*$}E|BI1Dpro<eSDrc9A9s)<uVH|oLGV8Re5b}(&7?06jnbbe+PKBhRr1',
    'vMM3g6NTR<l_0v<RLcBFFIQpkBscY+}2KbBRiG$cS_vVt%y|jtH4Na1*g)jDh)p7r&|A27_(o%@JkN&X!QNJv+*uWVB>x5g>AgA=Gl0)wVD}kRfF#rWaCXrM`(85M*Gu',
    '`>4?F3T2GJI@4BUTl!ZOt$g9YXHh0^`<<GikuRZ@wm#%=+FXEH;;Var>RRNG6jEwM?+<wKE;a&Txo)L19cpYXkRAanp6PZqRr5(pr3h7g~s3YX1-D)8p(gR6$RB>%Kqi',
    'eEQ-38X_!PbD$4xk+-pq-l~jV==T7`F@V;PW4!skZ|+j*rqNB$GpP8IeD03d6)gMolE0%(s&-jVDFGTq5s1o<0cnRqbbKc6PjgA?9rrT-%EoXlHrhB-iTHim`4W35(W#',
    'N4iL-bH~lY>MPA>Q!8KYpTSyiw|M$Z7$(lk8#_Yi&JCwpu-m%r^0>-X7PU2(Oi@D|Kg{XswxkHDdN!wWhiouEn@u>CF(!{yI@o7E5RASt>o*i9Eh9-=BC3rMmJ|Y$O_!',
    'A?AMr~S7AH#+smnu4{tq|V*5x<rBhvcW_Sy2VRLXO+zK$5h{fq7L6EcN1`Kjsn<YdG7H@zwg5a9iwA2wY~$OqTJj{4ng`tT0IRWF@_aFXojzVGy+b`Vb@ZD9bKOh3yg5',
    '9>6ttnP6To*6mgZ>D2Y!GU!6q|`v6pr(+I<UH<Jr?*Pge)I|!O0^5jJTE4~^|4*Y^C@LPRG>-{+K-`gD($<G%q<P~gq*@7*_sNDfH=r2xuEQVnnV=tFatcPd8tFn3!6T',
    'Zh_cMGJ*HxqwPZ{bV7kS0pfnS%F$QG`ga$cj_)001_iFX(c8w?7E2P8U1gNEr>a~YvgEWPYIxMeFL(-#KmnPFf86Vx9M22E*$B$&$lSc(5rl>GoaG&=;RCilX`au`I@~',
    '~d`kcOYa7d^bPAOI@{<y~`V!gY$!OqcTro;+r&tG0!xzm<|)hI00((l5MW$W5?!EtFBhR?eZYiYkMr;@(aeE#Pg&-_d6No#a4f242lAE|Db8k(vK2>_o~(sBtr+#+xh`',
    'C8Z}f@?&>H6c$GGZRUd-<=Zu{nIf#&^k6IlXAK@;kW<Zxd+@)6!^s`Oc}GfYO`5+NU(QcoZNiUoC7(JGQ{K~8l&ZEz=k(yXCKa}7aG@RMYDED9>M&0udD1*jP+eKl{2_',
    'BPk;>d4e5(}tK=h?tE*CP48*i!-k9?#|p_g&llqt+Iy=BnQe%JrI)ls}0KlE2d=qOAL#CUplEgi*tR!N~DXs(_@t(vK73)owV5?0Yvu<gqa&)8S{mmkHy`|jyhnOc>iQ',
    '(yJ*6=}$hV<yJSB4Lu!jh}fs@rx?r<r}(mv@>wO>-pup{CsSj6R14tX_gX_4AJKsD4p=K`D!91+U3F#V=P!4O*?q8<;4KQ6-`05Wf`tZ7xK2#Y<rjsuwXA~l9fy{BWzd',
    'K?{C)g;*4{YF0gGP5ra(OG=AfhybuesQ<HjOE18x?>`8u-WmTq?#cQS5N5>X3{3L=9gFCvor35y=3HMtNmU89(F&aBzyFq0g6$s$nsY*IUCbMbk6cO!ZtLsSFqigJxJR',
    'R4|#i0jOWCP-DBC;ig@{JLAnjZ~s;^=Yc0Z#&dAytTAZHNi4WHD}F2+OOLfU@;b3Ojq;xrKZg73%Ui6wFauUQ*77-OtOW22*dQtp5PUp^Uh&L~Urz;)~e_7|%qIr#7Rk',
    '^FmlD8jw-|HO&g?mx9gt#;zO7w#;sa2pF1tFZ8r>xmm6<JCOtiO}-^cEvswq2&T|fcSC0Cd!elmK$^ykp!BI=_kc3N<s3#q2ctXVfPjGo&&o?$Vk$G_XVGxX$tLSdiOe',
    'KP!?KZ5M9;6CHEe%tWU?^(#bRLql|Ajal#gEcV-9kFF0zOXM+|?h6fcuxY`8J;U4A|C_EJe3o&XEQ{hgp~FN3a)*_bgm(j4oymdy+5HP(yMD66cWlnG6%8N~)*ou{1`x',
    '~zAIAf}wI2vN%My3dMPGM%bVlS+{wch3$>cJNQ~{))vIH!?<T!E#8`etFy(*A#iAXS==UI?cFpH*}84Wtvw48?LCx!P~3aVbm_^FRsWE0XHl@!q%b$8KYscExA};MV}5',
    'Xa%vWf_4cP9J5)$H&AMALD;DHZn~4!9Ew}h$7$lMnS04f*HEMgC)h#O;sfzX&LnLbtF9ns<o<A2dY1V|_S#(kpLr;iMnIb4J>JqByeqPV_5B)8>gr*ANH4sE5ath@}x>',
    '4SsN-3q(#;N9*pWG)@d@^*XlX!&YV~Wm;ki}7T%^4_WJFKNseY3{C#O?wEvVUKgK~PDND#(*o==!$*c72_682F?xoW#L+tl9M1*`Agv{Bql>z6~713#D#a3%bHHaZKK(',
    'Z6^ZQ?g3W;jO8>|k>WLvxQUgV9EH0p?{6oBuBTbg2_si~w-LxxPYy*Xke&C4Qs&p1LW3X-zhM`i)C1mVvkMe1o@Q+)I`E^^sj$}aV(cw;!Z@ks#*M$cSL0#UI=syd`*v',
    'e7nU=XJTQ^5XZoIC1Rm#y%i{#Mv)knvj;Lz#7dWe2uzNcq?aN2QO$L>A(lWxWa0_TLa6iFwrTKmq4ckGb&F0`zRZx%0NVM5;*U$UOWY5R6?n&b|{SJLm=Ta-uJd{M$py',
    'vM(ee=SK-Cf*a@Z7(wY&04xw;@#xQ=wUs6SB71{(0U+ojjDTRe;C=77r~ICMEqJ1z$W^|bX!-27L0Z=>wL{OBu!aF=4rWQB0*m%bIdX=D9e`K^L9$d64!3ik-_K&*%$K',
    '>8j-bAWBTqE$Ti*(?$m;|0Q{o3f@Ka>KjGnxJcs6jB(dE2J9Nq2MfFimTn4FHBsT9}UHr927K|Uq6;^LwUHpQa$1i^F$ox!AViD*jh(pwpb}v8hMTa!dA%?2KU*E2<20',
    'AMCQ1AKU=4zp2@g5gm&RN1^+m0J!%S2ww+c|;H5wvkzvVde}*9GoM#LeIO6l<wOU>4^^=|E2O@k>JXx#zoyqbj&?1S{E2flz3)-OyzY{NMLA+;OpCh4G>)3|1vJu#Frk',
    'j2^lHdfmczR$H&LQ!j4AMMJOQOb^{7EX2`F7KASN9xX{l$Pvi+Q~(2-A|1h;VeHmGE_ld_IP8D8HBb*ZeBPj4+zO62H-@Fvcl>wYCSwZmX1L8TUDSKS{CK(S3fp%>;H3',
    'C-r`HRCucA`u?6fUbiF@y!AgAs{sNRm?nxP+Diu<4hL0AVWY64&?Z1aeIbm&JkLIWoSScvcTfZIau%IQo?`11P~e+}KQ_C0jtG~N4ih+;7g`)(;Ox&pAf--(m(ioEMRd',
    'vrA7@|2TuEGrJX$Zz95UxVCJCU%1lSm^-#Tf=3RJZJ{p9=am7hBL{tH~`^e$YVYtmb6GhNnU=mLOm$+`ASIeHH7Y0Xp<_!c`ikFfioV!(sf#uB(ec{9H-Ms!JW4|={3d',
    'dq=I{BuJ=RA{BI)^ymb$A1RC3<_*%iwu)v<5y(u^a(a4M-CpvzOj4^ua^1IdX5k|Z9Y-mw_RMEfZc%oL|MpR*l!iio^G!bvjuh=AAS|+;a<m%!Z6_$-85)-4%S!Klswv',
    'eGxUdWJzzeQMaPODTI5m6+2$nZvL3r<AT8S+)~sIxW98b=xgM3VO?04k96$<h9a3s8fjzCZ#YqVSUIJ^$S9hC$OMOv|2CLu^~dQa*URNi^f+lZ3J42O*k;&glUNhO}3?',
    'Ie3+gQ4cPcug1PoN#!v0ZBg(UUgy7Oz0y$B$90m^lJ0gUt3{W%Gi!Qo#ScQMX70~Zt~z=StRm}N{u3gG)_%x#clP%;*S2a%Sh$mEMJBG$Dyp+~aCQFcCNqj>TdUhkq_l',
    'Iya`lu$6c+Dv58<i{`ca18uF79H7mRqgECcnD(@S><F^rg+G$vLV=Ymx7eUIvbU@;Jm>y+D?%?N%QIOX#u_FXBAn6pSG>(lsdYp2uV`J3;gOX+%1BzQ;eXskFH%6@?iJ',
    '$VAmlXShNl=BjbG7b6NJtQOtd$1D?oEVymL<cv;Xac*ofrEk}BRM8{$#(fe3eV#oxg#OZRtqyo%Qz{dKeIHcp+%Q(gMy05JiRr@duu4vSd<;N2%Boeg~CNoTpPbYDOLM',
    'BzO6gOy;7fg<tu^b7Ypy8^#_?xWKBK4@2)c7w4=24e3Y=D?sE!BZ1L>yI6A+Gh?&%Qtqe;jCEut|Th7VHCVeexBuAk#3T*j{xu=syb{@Mvva2qs;%QDaeS(YVz*zDw$l',
    'j65>wnSVz%=(`Po75mGIJ7ntB*rh<xbM8Q;dRID#_C`!1|`E0F=X$CXSh@@lxM+V}0P#V{<ihgi*Soo&+S5Wkst`^-G;kv1D1~%nX~Wuw6>R5?}rtuC3<f56`Hl81tyM',
    'wS!N4r3k&b3ccbaVy?X7RKbh;^vS8sSJ)QCoPikrSA2BV`1BW_ez3{v_bFQ?Fdjd3Qqo2f;`cM%F|61KFF%A;bgnM`l0wFR%(KXT7o|b$l*dAo>7t}vmWJJA;)_p@aX^',
    'YNI<6x{CzK_Ne0X%;502O))o`o0MLbSl;se@-NJik!{YaXOHPH`hSLQK86iqbT%dCe&FI+AlVMr3-VqFU8W{6Uv541-R_KINr`Y6YvgO~>t#wCX`vMZ6S-V9wl!-&GdI',
    'F;h9c_veomH!GeHK55t1tXq*wu?;t4|mx{wSJ%NUw&i#J}-f=efb_{Sp6p8(#2nF8ddLj`H+(As*H{PtVs!p6jNjbljOG|Z?6(MpH{b>m{#$c%eUW}Hy#q}o1yCIy{e1',
    '5)|shRt?_e%*4A067QD|fuLr;dzt=?rjjVc0fGajQ0ik?OU0@;B;3P__!XK8ha}_;UW~;k=+|2*kI_Xg*k5<{E{N5fXQT`*V8k&$uYYQW9_^0gflEeq3LcG@6gZr1?1O',
    '8==veP8><+_(22*&F$4@)(0;V>3hDeh)B^BjJZs&=EAT@RQRP>PNu93`|CE9~CY#edsn>-P@;4p_q#QxC(@UAz3oj<Qmx)7j*UrJyOeBr`{Dnx#(>+12kHq0}b;GdT~W',
    'ol5_Tp<N}5d>(XXiA)jdJIHlOIppbQ@BR=7q8VrNROP@@R1(DYUw`oZzg5=`62^mS`R$ztH9#I9Y2N|xeEHz=PaAaU{mpiX;Ty;X2qBdumRL)eE~+94AO04XQ;SreO2m',
    'Ef!URN3(%}2Z=@ToGtd+P8UT_Jn&GR31DeX$Yfa8h-RG3GUh2?o4Z`Nsc()U1W`uns3Q;dZTP(r?Ve@51KYw?8a(9thqcG!noxM`aU*UD?s(mlcU-Bj-h$vXf}ZNSBks',
    'o(j~R~H{Or{y`r0lHTgKVUotm8;Z@dt|ACHHYDBCaas9o&CLOdbiiU{0P+`9xmzpH$AESOifur=gFj8Ziwc0Q8!0?n@ydjs*E@nEOcX8JT$bYhP5<Nnr88gSQkxOP5KU',
    '@?2SVZIjjm(VgK-X&i#qhr^-b>WNrs|GMz1&a8-6oN_J(51thfuDa))dnZ-aU&k<{70bto0?~$WE%FIA4ZeYBaTC?*fJ*5TK(AMZmHd=;c!fE~|mmdUJr^Y!1QRe1UI*',
    'U}@tDvK*<VB<^3VVJ@uPgEe=HDUqktcl+mC>?Ecrq!f61tpcCr#$ZWfzc^P!mJ2x%>ylqZo?(jy+72coDMbiKe=w08BhmhBK_PTC5QlN*Zbf3ZSOPD67LxbvepNe%?f%',
    'iH87&w%EA*M_{u_uT<ii)uyoh1CbW`8bo$9hKjlvQq(#Bbx$x6LiN+dqus^27JfR2;ZjiKq)Y70G<%fJ_Hl`*D=;$WAD)SxyTr=iG!)kv<$zr~9&l05CSwFdamOXckFF',
    'B~Xv<jBF3-Kf$YpA5VRaU@;i7z2PCUS)F3eM_+<rr?SO0LYy2~2(Yix}a+y{-uPMuZj8?3R}*s8Hj_`>dP)!t$v+jVVEt5`o-t&T;jgV+tDtf`i{;)Yp})ZBNYfpi=x7',
    'G?^1x$mJ-?{w^J=d~o5;}T{n-fIgs?={7RER&sOocDfGVn%WKRIA(?9%5A>YNuQ7QJnf?GYoHlogL}krDbQm-JYKyp_K5<vsY#@J=eCJGZz+Xb&RI0Luwf3AhocqayJ2',
    'C(G>>88FBB31Zf!uH-7yl3II#{f>8UgFR^{p!mTHo!5}mo;o9@p%ZDU<BXetFsKEnp`0AJ6Z(znxlBtl1Moy-<8}tx~SQU-uPP1LoP8`$x{>BDl<wn-<@z3MrD$obXJ*',
    'bw$YC0+vZ)%=Qwt~ZIa)qQSkdnLDI4+JXsB1Z_;tbsySmZlx9(Dmx%e^o=JM&65_ktS4KZmIptQ{>I9W83_X}Nz!jyAJ2TgVJB)B<{*nmc8Qj9ha&ojt_z#AQ^AKJvXT',
    '5}RHh_$>?=WRq6qQN7R8Xdu`tii$0tdM(6xMC85No13+V`2~}V?zMoZIS~*w$4<#vw=G?E(@l|>!UHck5RK9}uVdIoPHb>O1uf@dBMf?Ie`b^^BzrIhI$l}h<8Ir+k+A',
    'a}K!T27Io<;Rz(Hc6!~Ej_Yua}%KR_PoSFmx}aVKL*rpBI6&Sei*@`9sS&eRDUXg_|>CkykpSlmAYDLs~ExXGrh@ARVB>RBuUvP9A1Jkx@b-$0_P=d&ZHMgK+}k3N*q*',
    'i*)y=JV=n=P_Ncji^|y#8M^E_-(J%A`VN=E5BSx#@&8_O~C6-lpAtXd4du7GnTBSm6UkCiM-H_@hqVXi#(KpuIvqxx1#*{jtU#hPivNk&o7p?VQg}>QDKBRyFChQw}Cd',
    '&K^g&AxZ&?8*Sz$`8;*J>bO9~>&e@#->U2gloq2&p=KhqId2i+gieZlm=Eyjtt2F=;mT{;t79-eu5p{2m@5p1*Zw(Y5dBHe%e#<)!kYrH22O^kwlolS5PsHVJW^ytEU@',
    '{~jD|KWGq#IMaT|0Akj*hgz%w>A2J{p>@754A%JQU?AX`c5tH)`_xaEuU<la)R7+qQ05#x3_|#^>&)H3!}#zTHC>dvOQrs|4L1y5>r&v*w^nHtCKh%!WnjfQvj#Cpa!m',
    'O(-&s!YTclX`VU0tUv+VN?$SWmt+~~!MwWjya{I*GxaGJk;@T6mLAv6WuR+pmgYnGZ@6E=gAct&MM7-8V~QpF<!=jB0Ks%euhO>ASCNh_tq`)HCGn&tqqarQ<M}FXi<V',
    '`6qP@|sJrPU7HTPqwU@l|~y~PA|L0*Vv=BqYLEkPy$HAmvDo$7{w)foCC0}UyY*h@(5q{BoPPSvzevnu~EI@jnVYCstpxj3#!G>=+O)4-XUKiHtJQ9k6+DvLy2ndSFxc',
    'br4igWIzN8sN(j1~GZ0k}3jlf4#wW_jcB6`}+)w%iW%#QO2gT(sn~jm^_z<Y%@z{*uKPz9Kt5UofM<b&~gmZu(@KA7pJ829x@@*yppb?+p<J(Pf$z*wI8=erl!g%aV!v',
    '_+e!*t+0i{o$4GpInjeJ%ldJptZ)4&sKA@dde))h+lWF|cL968P;J_7`mR=5c*L!^pyvb<RyWo0p-6B62PZB5-17?-7_Sej_@{&)#k}hm&Wou{W0Xx`b)#M(`P=O@97f',
    'LoeB-toe+_;=yyG|IhdXP=XZ%_1<n$)h7<!k9$S-uu*HM*~ppMO-EuWUwu{1Z7e*}i>IsvxIo`pEp>bYCf}?Z#F+m6`%Pmv?~U2sf*UAyv45d$q>(%U;R)-HKu!=QcGt',
    't0lsON3dEsv<)9?E~Z+YgWM7UHpVN%R*t|qJ>QIEBo;K5EoWo$wnOFDZa)O6K;IZqu!=QycDAfMSqdqIE8|T5z#37B6jwauk&_?*#1vDujCOZD%#SB9-~os5zjx%JJ9y',
    'iT+gKw)1XL<PhEn`f0tZP-qDaF+=2#fPr#c2GB2ZqqseOT?BqWJTNo=a2HZc(A*%=8aS(JE&;)hb<P&UpLRRn2*HuDO%zhLL~C(Kx3N!7}chDiS2HmmQ*NVv^y;4T_A2',
    '7fqSXcYlO`u5m&Wb#8fHaCdvVCrP?wd;fMIvGVcvApYb+&_#0y=sqcL>-e7gxhJ*8j86=lDr`IYW3P)6$DibUD?M3r<0@w$)@EdM@@|k6mN`B%_qu`g{+o5(VHx&)J?l',
    'osmYv?t}DatqyouywSG|DO3lTez56|N@@Z9<fBrS1E7Fr0{6I-)%p2F1AV}r_mpUEHrHrLcrdD9gG6hBx8c^hTeW$^Ew~1a!p$EVC?&-2nzp=I##aI==<KdD#vXX6!m?',
    'R|{hj)c0DxV?81%wp!D0*~^kJe)uks<<Vg#UZk%>-!R``o)&j39#2DH3dAI8fQrgx|qh$I>5vS%Wzb8LOo3`UHKP2ZC!x0;2C@0utZ)?qSeHj*(u}L1b+%0syMif?nDU',
    ';0YXW#-sPFZ}mi*Js#jk?;XG_Mc9n>oxTi^;fvbb7}?ru$;KHVtF4m=LnY@HUbiMggz#5P<{8T~cV|lL5G>A`wS>o{leQNQplU(c2t+z-!d=4%BIkkow)Dx_RcpS?X;C',
    'I}XU^v3PuXp%H>6wkWeR)o+Gl_K=OVQ{RSy`lA`dL&&%D;Kgj+b!;y5dDaDbu^uY)JH&9r@F_hrr~6fm`-hh-jnR~NtF?kXsz&g=o3!2I^79|K-v>@QQjq=jkuS?bt-2',
    'n;n6UrI6ZMkczG_YNDwQ;?v?F(*2T7b^Bhp1|ln*S!3DpY7J_Sc|-plZ$MagRBCzlXy@KTf+dgzvRR@l_4RdZJpQbn26F?i7LPQA#=3&QaEuGf>?B;(lVn9id;T{tR4z',
    '#2{MCo5_m13o*CL&8NE0eNi@MhOqFk^q0^Hbl&v#Lcoznz)68o<FJ)_yDa9zB-lDn^gr~#utpU6+d^)*4Sk_jc1A+x0MwNe{?MTFqWOG!_`BFB~_&|&DBqBI4qGpG-S6',
    '(ctRxM^^gw%=xK3X((UKnkTi-#0vNEN}qD9#sIhk3&Xif6pyg-Ogb5j%j~@cfnuF5w(Y2atQeBT|!BEoC*RyyNq5fZE<}k~Ii^;4#tDGQ`2iH9<bGSSs%~@D5x!hLZ=4',
    'lf+mS&DiWu-VZK6^h?W6OSXt33g)C$u3B^JSX!Gwsak1=`v-4dUHs=d9mgzukY?W+&~Re3;p#g+r`yec`G}G&bw%_z@73v7bm~coHIl^<b;Y-|&<~zT$5J>}{i7yXnkb',
    'h5pr&9}F!-pbEp3{qi%LRO4U`f-@k-FD?&L0z-^jXT_?iv#bbdK}gIa)6Pz?R{w|TxHY1l^J;~hZ2N~MzLfsyeWAeWJnyjpV!v2oT%6J%q$D#Hr1<SYtakD|Nf5ku*rR',
    'ktz>#VwViNMfv}S)nwnus2bML2Q3=Wgk&cl#S!gF*PLs({(Sd>aKQEmxGBA`jqi)B@^Uw0(=d{Hu5ssq5zlA@0b!1OYtljqC(l7R%H`FJZRr+dz}{WY+5P<>O2z{#mA%',
    '>rST#qZ56=%b%PVLfao~kQYuUqEgo3U&P>rVy%bgDh<2kj+DYasqK%lzz({H(G9aibC*gMxhpx+tLW(#;A3l7?0rAc+*WPLXd&Q#uVHp<ScA-J30>eS)@SnqaK@1@Fpf',
    'iz%$>CWUQ8a`*BsjuQY$uK2m+1y7xyl!wMge(m)Y?a?Qmx68CR_{OM(%^H)Y+j`9?22&6_$N6IiDQKNdY4KQc3!t$gxp*&p_B8<izw0uP6T})Me&1m^7NXkq(<lkgDqs',
    'DlozAoi}S64Dp`}^JoDfT|q_9?@Fv|B&B{3(&2r;K3_yIjo55bJW%T-Et}YK%Geh1d~7mF+o9V5#0GRi8+wb~uWqfuZUNDE!m~G2r;JFdCuBOftlXL$;Z=EtS6`f6)`i',
    '0?b;z>L*J75_3(dm%zLGfbDEzMBDWVleRST{Gr>}D^%UL#9-gU##vXu>>W^GEPTlf(ZK1L6{xLr)RXiN~9B%#TzzML@mv?a+>wlM1N@}HI|^BfQ(p7cVps=z~jL>Vm4f',
    '5N?<f5M|?u_})gGq-`OiZR#a`;6`h;?<t1vL|(e5n&$itzYfK9=0(X8sOPy?|v7H3N?Ai`qlX_DVp};TWG1kj7TEkRrB&!Z?NZX*NmvV_+?Xs$Levr+|WSPqQ~8|IaXM',
    '#=ry90mnAeqF)J83({p{OrRVq9T6DT`NDBZk9fQ%oWq-X|N24^cX4)CXT<B@;Oxry3r1%${G+|v*woqmQ=NfjUUJ57j6kEvITR2k5JcpQ(kbWcGrj~e7uvS7FiojPzeQ',
    'n+O_Jc2I!%~lQo?jj|=I#APZ5u9$>c-o)DHd-`;QIc$?&3biS!>?n1utyjZT^quNi;@Ds2>S&R+_N(pj(cbfIA)FeX|AQVzjnctnnOUG3rfP37`k32UsmC(9JE_OVDAT',
    'ZMayiZq0F+Yorwt(Hu%dc@Z$CdqjG`V2hj2&M5R@HuWGOPp$l@fV{{CKtA=hLZ>lem|)clOTYJ+pNPGkg9dq*#O-T!v&g7?A9l0h!p3+#JS{KQ%^c0<VGus!$o+YGLCP',
    'dN$FAAQD`_WpclNfcjl3S<d1!NL&%u}5@nO(9vj+U=1VgYRL0kuxDNmi3+E2M#65{<HT;(ax!r#v@F32z5Nq!!(mfMTlcLuXVyUTycQm6`+Xj=+A##xN1ZfFvtq1`m7B',
    'xEOUPkiP%E`*<Ejw6N)^q5Jm<UyLHojOx%w%hwMVn%qC2x&@A5?-ids6z?wTSFlzwo3fSN6&;eXQv`vdF5P;SCAEeH+sHErLMXuVNy_gs!%=PdB$K?%#sc6^Ij0ffGS5',
    '0rm{$?DZKIj08mQ-0u%!j0000800A|fT?N%G+p9DH0Ex>004@Lk00000000000Du7i0000<ZggdGaBO9GUrj|*Uq(eQb8=%Zb98TVWiL%{WMynaZ*FF3XH#@<a%C=Rb5',
    'KhG0u%!j0000800A|fU9H^<%m6$90C4F504M+e00000000000DuAaGynieZggdGaBO9GUrj|*Uq(eQb8=%ZaA9X<b1y<~Z9{KvW@%?GYIAr{O9ci10000200IEA0000z',
    'aR2}S00',
)

def sha(path:Path)->str|None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None

def find_root():
    for p in (Path.cwd(),*Path.cwd().parents):
        if (p/'Interplex_MES_FE').is_dir() and (p/'Interplex_MES_BE').is_dir():
            return p,p/'Interplex_MES_FE'
        if p.name in ('Interplex_MES_FE','Interplex_MES_BE'):
            parent=p.parent
            if (parent/'Interplex_MES_FE').is_dir() and (parent/'Interplex_MES_BE').is_dir():
                return parent,parent/'Interplex_MES_FE'
    raise RuntimeError('Run from Interplex_MES_BE or the parent FE/BE directory')

def status(root:Path):
    states={}
    for rel,want in TARGETS.items():
        observed=sha(root/rel)
        if observed==want: state='ALREADY_UPDATED'
        elif observed==BASELINES[rel]: state='V04_BASELINE_MATCH'
        else:state='SOURCE_DRIFT_OR_MISSING'
        print(f'  [{state:24}] {rel}')
        states[rel]=state
    print('[SUMMARY]',dict(Counter(states.values())))
    return states

def payload_files():
    data=base64.b85decode(''.join(PAYLOAD_B85))
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if set(z.namelist()) != set(TARGETS):
            raise RuntimeError('Packaged path list does not match manifest')
        result={rel:z.read(rel) for rel in TARGETS}
    for rel,raw in result.items():
        if hashlib.sha256(raw).hexdigest() != TARGETS[rel]:
            raise RuntimeError(f'Embedded content hash mismatch: {rel}')
    return result

def write_atomic(path:Path,data:bytes,mode:int|None=None):
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,temp=tempfile.mkstemp(prefix='.mes-bomsync-v05-',dir=str(path.parent))
    try:
        with os.fdopen(fd,'wb') as file:
            file.write(data);file.flush();os.fsync(file.fileno())
        if mode is not None:os.chmod(temp,mode)
        os.replace(temp,path)
    finally:
        if os.path.exists(temp):os.unlink(temp)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--scan',action='store_true')
    group.add_argument('--apply',action='store_true')
    group.add_argument('--verify',action='store_true')
    parser.add_argument('--accept-reviewed-candidate',action='store_true',
        help='Allow writing candidate to a staging copy after reviewing diff')
    args=parser.parse_args()
    try:
        root,fe=find_root()
        print('[MES BOM SYNC UPDATER]',VERSION)
        states=status(root)
        if args.scan:
            return 2 if 'SOURCE_DRIFT_OR_MISSING' in states.values() else 0
        if args.verify:
            passed=all(x=='ALREADY_UPDATED' for x in states.values())
            print('[VERIFY]', 'PASS' if passed else 'FAIL')
            return 0 if passed else 3
        if any(x=='SOURCE_DRIFT_OR_MISSING' for x in states.values()):
            raise RuntimeError('Unknown local source changes. Collect current FE files and rebase; no writes made.')
        if all(x=='ALREADY_UPDATED' for x in states.values()):
            print('[NOOP] v0.5 is already applied');return 0
        if not args.accept_reviewed_candidate:
            raise RuntimeError('Staging candidate. Review IPTH_MES_BOMSync_PNRename_v0_5.diff first and pass --accept-reviewed-candidate.')
        payload=payload_files()
        changes=[rel for rel,st in states.items() if st!='ALREADY_UPDATED']
        backup=fe/'.ipth_updater_backups'/('BOMSync_PNRename_v05_'+datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f'))
        backup.mkdir(parents=True,exist_ok=False)
        file_modes={}
        for rel in changes:
            src=root/rel;dst=backup/rel;dst.parent.mkdir(parents=True,exist_ok=True)
            file_modes[rel]=src.stat().st_mode & 0o777
            shutil.copy2(src,dst)
        (backup/'manifest.json').write_text(json.dumps({'version':VERSION,'changed':changes,
          'baselines':BASELINES,'targets':TARGETS},indent=2),encoding='utf-8')
        written=[]
        try:
            for rel in changes:
                write_atomic(root/rel,payload[rel],file_modes[rel]);written.append(rel)
            if any(state!='ALREADY_UPDATED' for state in status(root).values()):
                raise RuntimeError('Post-write verification failed')
        except Exception:
            for rel in reversed(written):
                write_atomic(root/rel,(backup/rel).read_bytes(),file_modes[rel])
            print('[ROLLBACK] Original files restored from',backup)
            raise
        print('[APPLIED]',len(changes),'file(s). Backup:',backup)
        print('[SAFETY] No DB, log cleaner, ECN, or Backend source changed.')
        print('[NOTE] Offline checks do not replace staging SQL/browser integration tests.')
        return 0
    except Exception as err:
        print('[ERROR]',err,file=sys.stderr)
        return 4
if __name__=='__main__':
    raise SystemExit(main())
