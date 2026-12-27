#!/usr/bin/env python3
"""IPTH MES BOM Change Review updater v0.4 (REQUIRES EXACT v0.3 BASELINE).

Place in FE; invoke from BE CWD:
  python ../Interplex_MES_FE/IPTH_MES_BOMChange_Review_Updater_v0_4.py --scan
  python ../Interplex_MES_FE/IPTH_MES_BOMChange_Review_Updater_v0_4.py --apply --accept-reviewed-candidate
  python ../Interplex_MES_FE/IPTH_MES_BOMChange_Review_Updater_v0_4.py --verify

Only edits four FE/BE source files, never SQL schema, data or log_cleaner.py.
Run on STAGING first. Backup is created before modifying any file.
"""
from __future__ import annotations
import base64,hashlib,io,json,os,shutil,sys,tempfile,zipfile,argparse
from pathlib import Path
from collections import Counter
from datetime import datetime,timezone

VERSION = '0.4.0-ECN-NOIMPACT-UI-STAGING'
BASELINES = {'Interplex_MES_BE/app/api/v1/endpoints/modelconfigs.py': '004c11f32a1e4cb1dee3ce79d7ded90401811527e6e6f3375aacb7aa114f3e89', 'Interplex_MES_FE/src/api/modelconfigApi.js': '80d73ff7bf9d598a53552847aff490a4461a34fc44491c67152dc583b00c2399', 'Interplex_MES_FE/src/pages/BomConfig.jsx': '0df501256bab731813a9e3ff5f1b3bf6ded35851a060afea864193fe07841590', 'Interplex_MES_FE/src/store/ModelConfigStore.js': 'bd5d507fcb68a5ae134cac62c3c7ade0f72c523bef283bfc06d940a240a473c0'}
TARGETS = {'Interplex_MES_BE/app/api/v1/endpoints/modelconfigs.py': '17fa189888728cd250d9e33a533a67092add1a1c48e08b670c6b69b785cc899f', 'Interplex_MES_FE/src/api/modelconfigApi.js': '4bece3008643efce65aa5501878211aa5d4150eb09666671b0852646fe3686be', 'Interplex_MES_FE/src/pages/BomConfig.jsx': '417dffdc4eaf42202b9bd565561cece07799cca938c0fc57f991a681300777f8', 'Interplex_MES_FE/src/store/ModelConfigStore.js': '91cf3c45d811e8ef4bcb164980494d28a51d43094d3d35c4d000fdcfaa15d47a'}
PAYLOAD_B85 = (
    'P)h>@6aWAK2mnHBn_YRuFPiEe006pv001=r002pDbY*gIY-M;~O+`~*LPalOaBweSaA_}gF)w9qWN>e3Zgg`mZEs{{Y-4Y3W@%@0E^vA6J@0Sh$aUZM'
    'ub6m&NW#fl@AmScy7*A9?Oi+Pl^t8Y?ZGeviX7RDDN-RRdsV|glK?HyHfVyj2->3PrAg2v4cZG*Am|!xKKPpd!~aR&j~Q}?q-@FFyGw)hhh2%Bc{B6o'
    '{hs$mgE$(Bfs>@p$QS-_6ve4n+1cEU#;J^(Voi=@=p{|D(e3W6zjEa$^`o#UpnW<{9t^N|^3A{r++#VMw4!*Zf$Yg7fu`Ifos9hONWa?hlN3PvF8sR^'
    'PMTtypgO?=)!-Y6?l_uwPMG?x?)ub8<cr9YL2+o^AeFBGYTpmNkrO*ZZsv?eEwA57cuIvCZbhyW<n4wCJ!u8<$Z;q9&5go=f0XEcYfotgtMoMQnBY8|'
    'q_PWj*p<mB3KQAnudA_iQvGFr<iQsMn2b+-S0*j#hP|^WJ{bhjnTF;J2GUKX*YgO413&bW<6aa3u+8w)34Cwe4fj$6_#mc@6wCRh)*BBVJn-Z|9Lcoj'
    '_3MrH0|9?t9~zk`fp+*jjVIgy|0cc+JZMS}U|c5%jJJSdH;596BRmv~i;H4I1|t~#**J7@hw&K=Jpe*+(q61EQuq2jKb6C_jaxM{Xf+N}nB93c(t__T'
    'w1w)`^1WvMhS1-MjMwy}7e+=Sphs!6z^}$zB)>H$b)W@)Yz2|yC3=o6eAI*8avH)Ph|*I5)FZ|Dg#i!u0LXtjNYx;R3R~l(X{;MGMa^tdYl;r+c0&(E'
    'Bk{kZ*bmb>W2~XDmyY95ArbfG#rob8vAgn8>~Ftl3nCYw6ao8`0AET^B(4)K#^XSW{m@Sn;T$=Bn4~~`!*S~L;rY|;7a|6F++0gq0C6o6VFaufkD*n1'
    'EXA|+#bi7h1wKH7QQo76*vSWI<McR+eORA=Dut7Z#DV`)e<)i-8hS##*g5NsqhSwclGHQ&!mbh3n+Va*ynb7ga6>G<Pgr6a0-WL${RCIygs#j1HmP$%'
    'L~*f+IfQDJ6MO9VfP70V)>$g{Tp+mRcb`0gKCq8|u)LtyQV=N$77pXsA)ZJ8Z!YYSTu>VZ>!vjW#b=Xj0Y%go;MEI2P3${CvOqIFIGnP)3`$c3u&sBU'
    'xH+O2;{Ntw(?a3Iu`^K<R)c3F8bcB7(N{MbjvN=c*u*L?OTF90&b%x|)8%EUruW;87e0^(s3UV+6iLJtG0%b^CsKwm;{+zj53mt3r0~P4^_J($+*_FJ'
    'oykYfPsk9&vYI5ZJxvn?28k0wDyYA-GamM3%qU%0Xtbb(KdR^5<f{=Wl2T{=0vWK>y#=gIYNW7im;^M0e*rm&xw|iTu&_1;>EQz9J(9ywI-!;Cz={Mf'
    'sV&Y&;e~+!9IxegUVRjn=A{>NpZVZ$ZDFEC44I1F11dj~p^Q<8GG_}?;~?+M34)aKh+Y8Mitq^66%#h-C+}v6sr(`D77FYxYP5#<(y~|pT=l-*{b=F-'
    '>&@tmwii?g&>ils&9FHWMrS>rh^a8a%{3btmQ7*xB<)3COe)3siu#96FqZ3a9D!Ym%cYO^U@N^!wULHaTd=l7P4279Vu`SCaY`RF6c{6#M{onMfm*};'
    'CznqO=LtrWdu(D{x>1aH1Jg^sk}lYHb+mx%3kwU@(0l7!>#JRHunIc|N-<0io8kb~`=NNY3qu@u{phfDu({LS=)sV^t<Amep?JBmzPm0CX!{Ofls2z6'
    'w`^d=O>wS~&{n9rXtV|rCJF=DQbJ7^tN_%^8kzj`VCis*oI#w9LjCQ{p;YfXjB1D$;T}8Tk@O5K<MNQ>m(A%uo;KYgH|yTeI+M4sBK7#qEC-CNj66hL'
    '53_u3j9puQvD5vicF|NqYWZ9@yJ#3|Rjl0`18t}U7rA+E<zT^llS|h|1skh?11|zij!0)ru+&k$$m-R%R>gW}ZD)J4(<M*jkJvflRXtj03hj^d$WB{E'
    'KlQ+J-3}X>=LD_~H$yW%Gdlrg%4M#zd)3I?E7h8r^_ycEPwKX}(*lrn%V<9+`bonEnIL3;WDpM@6jpMse4vZ+lC0I_i(wb3KLIbPt~$4I?=6%1*0tTR'
    'w1FR>>uEjB95b=JEYzsjGETI)MgKe$o$J^CvoAi_xcb}9bJ4x}s~4iXasB$oABpbnHauB-YT5XDHaU4c6y0NIB2KS<Ax=O24sg6hW#ZkXcSUgZ@enxw'
    '`t`3v5sa@d{{~vEyz-+2JZhLYHU+%9*O&k5h-YyG&qB|H?|@Fbe*GhHdVTpVF}%L~`&2Bz=f4*H>&x%DBEG)-L3p&#5=I{lMkLp-|66$1m%nsiiXTVf'
    ')W5#`b5|H%qv|g{{r>gkcf>cxlk3;NN$J~PhR5RM>Sqy20T}lm{Z_&HHoRsM*(9fzn)buoX;z;K@0Gv2upesQ1q5WFjo~$$-Y>ngJz!<s<6r*Cr2C5S'
    '0L`nBQ~D@Ms+qPBYB5C!e{SLK_ns_0?yc^wuXNYfm<?PC$1srk$eEyr-nJt(v+#m^1wsSen|pJFnnSCSGl16Zk>+rPmX-`xh=6YkCxA7269%enI{GJ+'
    'XW3e;$=0(G^{kf*Q_hJ1=_h+@M_V!%cX{Fb!k{VBO{7=AG9MgYU;eW%((Bhhj1*5$`-T!j<N;(8&Ypsr82TD>@I96TAe!T1%PGWXw0bCBzyt(rofKx6'
    'uQfvH^07!!%%mViej|=ipo}T1r=%+`v~3XZcz#h`f>#jMHraAaaW=AjC?2<1v_8Fl{VyHyd}C9r{_ju4m&F!I+O_M;e-~Su*Oz~`FFyU=_2sw4-nQ7g'
    '`c`M-bI<@$;1L;6yc6Sq1zA&;FIo7YtPCt*2RWoe6>iBxbJVdM?khaDf^ZcBm{XfJ#!c}*YB5Uy5I>tb547fQ#-P)F`-vmmt6w!0+mMnlLbg+wJL751'
    '%gn<IE8{d;e6IXm&;dpME%R-|7>pP+m*&|HKNL?|Vs&Hx`t?scK!KNkVG$fK-9KzHogrS+sD~ygF@VVBq~1xyU-=oEh2(aaNV5Q{sT(j&9c+NL9#4Th'
    'C5~BIL9=oW$hD13{!S(S3TOphr~-cRKq37PTH*sh@wdUC+FcQQ*O#B5l?7(<Q$&0h&8*8$R{6!3NhWM<KUaP0YghjTxB`(k1PkW!`yz?rw09yW$#ORy'
    'OJ%F1@zoE(L{TP9;`rj^`09r)80sh|FMkF^dHG8Ly_9YBwY}|5rs0THyzy|9)GelJ7RDkE(P(U;tkl@#5fE-a0f~L}^H79Gzy0L;@}GPb;yC-i^F<wc'
    'Ou(cIai0Gso~?tS_;WyVNW2A0`A-ZZUi}KV>h-VP%pwD8QmlAG-w5p}uM%u**h9_Uik^VGS+aXiC&1dZy-AYF;Uj`j%Ryuxg6OD6G8RBpdi$H5z4hHL'
    '{MQ8`JxO}Z)4f%iLvJfO5_P5cn}Q$0$W5^wcxx2u?#MI#u$ip5Ct-9JNDtaHtU*3p+1g*<6ZN)|Q0;MoCx&g<D)<-npedH}9vCVx1%ZxMWNT>_4OId='
    ')gr~g;AM{1!h4v7K5MC@AQ>iL#P*!T_5I~%4lr(`00CBDLnx3{1%%wJwPf47EzL<A$X6Y)_1pj0FH1P_;nkmRv;KV!!tm<51?5VHlOde&tKA@1N)|s<'
    'NQr5auT)7lK+D9{G=R6+V74;2-TvnTEOK{NH&!~&*TwGohnwp!LDET&BF3I@(rD<rVh<0N-eLM#4CE<jxo31#if2|G_#VS}Ku02qJwJ4Sop$!S;t@O5'
    'xn)Kkw}T@tGOq|H=ZT>V)7AqwaFRp;hj!d-R{~vwA(I_hE6D>CzX>LqAExSH#5fGHEH~v(aIl40xJ{?#2W0H6gcCmeVIJ5Eol$ZerIk%Il&8^fH#$q&'
    'bOe83H#}6w!aa=SxG51zFY12-I^t=PGBHDEDCr{|upuY#s;rRiDMo5-TL&Oe6zcp!Ni-eR%_6x?kq3Ai!byb0PxJUSf0ze|YUeo73)IfOIy^zuQfqK*'
    'o<L7IVxq~<f522VIvtq72E)@(uyPZO(V9i?G^9p9M#lzt&dxJw<K_^u0qJeCSFMJ#XI$%$Dp?>Hw4=xQiI0K}H17{4y}$?7#c^UF1~Yus%zQbu-Pzem'
    'CB-y#1g@<PC#*BqTCKJd1Dl1ZN>M=D>da4%0Z)MhppTUF))Co6I0H;p;3H&M=BY2w1k#W6T5PjCi}-cU><n5&BgrfTb3R4Y2(!WiW(p0`J{+Ss08@Az'
    '$5Qbg1-3yrA0wG0f(f4{;Dj^`XMq5PfIJEW^B^BskDT<lrI%?^QWoQdnFcb<g0T(pzWB=0($d{Xs;15?A4R8lPX8wgX^CR`me`euCzgvWrFIE@t&H7N'
    '(6&F}lNM#B5~X2KvR)%Wr4D=149U(4@QZ$d?26yFP@dukJVdD3suOVXGKx=JiJ>!WvnCVQg0?-Xl@C<Q=XB+BqU?|;JAtXuCe|9|^P-t0%iNox&tqw5'
    'Ityk})!R`PGm1cB;~WV;8>{AxxyPjPBU3H$^g&0}1PyGN;~&7R&`U-1D&->G6Ab?&duCMQ6Uks=LEY}pa4q9h^9TN^V<^H~Q<ww?hNvcxrZ9=EDGrF%'
    'K-eIu6)8>Rl!n=A2AyGAS=N{ixx9YVvQD_N*L={$+qu~hZCIb??M5q0CQIts$9fH#)JQ%$Ay^Mb>|5kS9SsJFOgT>gxUs&}BxwM>8cmb~hHAm)YMTth'
    'SR2JOP#ZCRz%bhi^g9UV@S@QgIwQ=kONwV>=GGmkgVh7YE{BanO2s(Sq6;Tyb|9Zh&-jiqD--KyG6qR3hakK>CF7YOTVf}WKn3uXOj<)K03kL@qJfF5'
    'g^#V}g0LSu7{svFjI?ZFnS>p}W2tAO%eQndLp-1_hlC8{WhQ*+YombodGR#Rh!W>8;|n#*bNcT>dpJ`t^-#QYf)mnJtNXjV>z%H`tWpr1eF<;Lu7p8Q'
    'S8T^4RB-OGA9$b(#W?h2tib7A+F03o3i`~GiEy2e&M_q@dzmX*!1oaLHJIQV2kmGW$B&td6tpDugFpq9$u>DVMpA$s*!%hx7#%TavzD@H99U^TkUf?y'
    'dCm>+8*p<E^I1p&X$wW4G_piGJI0_aGGV?MA&8%>9|AN%HEjMvYEw*T(omVy%A`VUWhu|Y{OlUwnWI)vin(x#kHvn$)3(<_ZHmL^+BF~BK8ZGPv3$dn'
    '`Y@l9>`4LlIglx~^P5P|s#$4SM$VaKIS(k+sLA$So|01DuZq;TJe%eoN6@v3Bk0`Qs9DI*&dzH(RR=5t*oNBX^Un6}daWS0!C~;jv7E&W${~OLW{^gK'
    '&ZAITU5Sgt8K7)n^Ss(1Ql@x8Y}0Zq9>5d=)znBGK_t-5h6UjP?+o@(J*!!yAlFA><Bn-26=*RX5EUdwI#mlHk<Uh18cU#u2ZgiES{{LT#7JC(i7v7_'
    'sPTD_%KXL!@bhWsLDiv&*^Y+52BJucaXOHI@xcRPGy}e@uXa>!D`JHha=WumLOuoiCvhnKTlsKXk$aMmQi55GrOpcKOW<ibR|6Ln>1jo!xxe7Ni8R6#'
    'G;${$7&c)SjsvG4{y~oo$3g0kC_VDX4<$HC+B*c014(#SNf?Qbjh#?N<0P2aj-0}w$d06}yh)20ABsKl8G+CPSQRZwd%SUisurHadKRt|1e|D^qQ|)v'
    '9c`{L4)Q~L?p;pkGOcL*Q<gNrXlmBu-DRt}9L%-xiNW2SIC5e4rDuUI+sZ0%{B_!{mz&)UQQzNL+uC0JpeZ)Cx9F3tve=;J6)vMaoxMeqn$23UYIP`+'
    'Vq%slYn=irAwcdm;Rkc6PKm3HMbr-O;XNS*Q<kG7bN)SLXVH$rbAN!Y71FRF*-LUc%kZ%(H0o-qHvT~h6-9NSc;gL-Xp96Ah{iOJR1>=rPih62V?>`0'
    ')cgCOmQ7Csxi}DU03hAOrxGc7gxij6n$xbM^5fU6{)p7TAzOUhAgPY;72f&PA!e%CR$KuDYtTv%%4tHpz}q4q#Igw}XTw?}%LrAFjCbW3nLrf(!hFsz'
    'SWi{NWff4}_7FoW>hq1jl}wlkxNeKU_2;6?GdHW90d4E(9~cj=obC`B!uA>T7gS>8ArUxuI11ubla*2q#Ad8u5@)C~HF60XI9w1lqlE2l?}+;2r6t&Q'
    'C2Vazo<np_m5}eFgcK{CHB%<T6qgEa0JbP-#mzm@+3t$Y{?=C2>#x2qY6pk*!nSwU)_29zkJR96>wBwnOXoaQQ86Tj3J9|p=X`9%Ip-#jZWM{36Hc;?'
    '1&T>BiH!OaOk^rn3f+k*K*+}*V=WDe7@CefjgrJxv)57(!}ONuW@r_%y9{RTWv(dlMSjSM7Q`YGtk`fuFOaN(sG*XNY+BT8g<Gvc?iZM_W_ax6M=50F'
    'Vayr!!9~B@Pqq1$MfwY@yQR$|!;G{|I)tT+V~VhozUoWL&_0#%S?s5<;W-~CDU4T@`#yz{4>s2@=^aHc{{J<VMS-7<l!?P?ezuI?IV>QZUk5f2?P`h9'
    '=xHrG<(|m~;+5Z5Bda|KBQRZotYQ_WF$oLL%vF|6m4e`T9Mm)_Nky2LYGrS1n0cbjO<;{(DML128Wu$6QJ&ZEc)ZpY8XBuy0Hf1q;GJGyo?d0V$dY9Y'
    '>}&X6%59Xw0qvXF6s;QVSgAVW0j_aQBVa?#7K+>SsLCZW%qa7S`G&v<cg&KerWZ!4h6c{=9Z$*5RP5qN&IB-bIIANpPl9b5GknAbPS$za`DZgrGAV7V'
    'Ix){qI&)xC61+-CtVCA7xLuw}v#JXv%31_l0$!lo@>mx6>Y;#q6(!pncAF%{KQp%oC1YiNQKfQx135?dH(%Zn{wY~of>ac~rL!ebL)g$jCv1&XO0AWz'
    '#i^K>++ZbcRX~F&)~uAG^SPzb44F$b6yV{8q3%FOGYo8S+HI5s%5$Z=UQ(?Ez1>yn8rA2CA9|+R#%C-m3JM%wsP7dD8Lfcoh=fftI9!Pnc|04hB~;#u'
    'CXMS#IF^{G0wvfs*J=$t+Z_DG4Z#Vzu0fRyH3gP0c^FAuHtvt8>$f@=`wNdy%t1%DyIe?61^-CfWl5QZY*(y3(qGCg4SBUk%f$AMds0DuH$=p28sS;l'
    'Bx3L2?R1t+8NfUyhgokrr3n>^fNC&fX!xYu@NuDG**UDFz+%=Pkw#TbQY{&~I8lI#2Y5}j`c7nsW>KSorVmVjP)Sp25pu|QXkn~HDN$fnBM+rf>Y(ID'
    'x7BP^L?Iwz4e$UhHA;-7(kI0k7PVVfqQp@U^Z~af7LY;A-ZS^iF53vCb3*a;M_9S!fhwmf8o)Nhk}_0VNy{GZ28R5KQ4&-$QixRCdH~Py1R5M<mQsn}'
    'jRi!Lo2M!)u|jWC>}*_L{&*Ert3Te%>n+#72?IvOvP;V0bV59^$FcT4>a6C4n^=Z~x>Omll}wHKo4c5~X#{!Lk3fKrlnouhI)_*y<?``Tg3<~-S)ByR'
    'S(`i)=(jfs-Dx?S_fOKCH3M_%8PJgCNoPO_%v7BK@l&#8@#)lhpo&G#cKS2NVaQvD+#K%BIpo^!QxO*Am$y#(?~s#j$FJWy>A#OoI^_s~-1LD=ds!M;'
    'y$0<^<Mf4t{+_7yqgS}1S~*=v6EP<@Sb!SB2|1IYFsrJz_sulhRp7+A4frC<;^2^zR?IDx^o${O2QV-S9G8k7C<8-s(X>g|;CFr=kqjK>Z4`r_zl~zN'
    'jbh9m#V9&VUwlNP!nwRPx^a_lIh#AFv^PAnWyxpZ)m6kvZU8Z>qgM2x*iExj?a0~U3c1DY&elid0IjTk&_*-UvZ2vN0bIdjUEM8q`Tjt7#CMzO6oLm2'
    'vyvIEjZ4P;MewEMupdllK76K^=-jC7{qEl8+B$h_+B!4xhyfnvMFOxWr3);vBnMnNN)HyJ7)&Vi^c=oiQkz|rt($;Vj5nh?DlGs&)wR$0h_fpjoXgyg'
    '#-ZoL6TXbHk46Om$HY9U1f<I=CE0DBbbU{1|B&z#4?7VfYLo4j*=qalU%aR4wy*$+Y#~g(y{#@REB_*CUMpYCq<|7)d$d(O;L!vY-7|Kjm$>llrs}Xt'
    '{W#@MNrB=5=Yl~~EkY<4ovmWcXne{SjKU(L0q#hGTOp!QQD{E~Bl#HUN`{y?>SZ}eED=?zVmEfM-bzy9ym*HxiAvaDYXjf)fyw{43k27~xhS$fJC3lZ'
    'H1HmQWFatSayTamD{^M=Sp5Q9#r^oQw?{i2x-2y`(?}Uvlo34u*#QkzVH!s?ltI!G`ypB$Ay<e|oEAkxqFBUEb}Ze?Sz(`B*L=Q-Y;V(}!rW5NzKS!u'
    'SrLm0?Ap87Dry59PjOEx5~DELEK81}?wH(=q&Gt_v!4(`mI0+F(CcHm(sGeU;SFQbDhz1kcREye<0(z=8OuPPI>4~loys9zkqmxC?uedFGaG?!6M1Fb'
    'rfP$@<F2i8k~fJEF%Gp%)`Bj(T9284D3NOkvU)@kJEM@+P(Z?~hOs6yCZW>nvPAAiQ<w-dUeLNrU@wfJvlRMrir-Rx$C7S}MSFKd6>41j7RSU)k74@8'
    'iq7oT-y%LnVWZ7?<hN8kWc!R^?IPf;qDwo;cU;fPun+!VG*0-MPXUt3b(mi{8maTzwTIc7QnFE;;AdOAQB}Wb7H_n5;eyKwAI%=0u{&Qe2f6ckBUG6+'
    '!hMZZ#ckCdFa%vQS*+|(+8l?<@=3AclIk5w1VdGGn#b;eD&^!7s))BxEya?u>0Nl<pBPGttT>vusy-%MQ1t-rpfnOX2YCCPPl=dCa@R(NBIi@sesxE2'
    'RukreF_#)ClAlSzX$EAb;!#V-V+|?GyM(eb6+{#xkG1-pR#>X~O)D<tLN|>*i&v1j6}EI1rl4d=Mpm)@d~RAmDTc)=U?fK(aN;A$8GNV%D!E1HZ!YKC'
    'y{PxI$mFVRyHJ6Kw=O9tU!JPE=3a@Na%mSelGTK!?|WL1WkjrQEi+cA7Sm#1x2~pYU5Shm{lKn6_076q+%?^=`NXOWCLHSe#VCe>vX%#a+kXdI+s7kR'
    'KLtDhjp|jk#G1C+47MVtw{*5aD?l$VoYY6UOrXfJRV9#ST{8mVi&REb5vdk&AGu`IQISQhkA7#9<C-VlVU<V~&&C#!acv45y>rHTN-^G2i8YF9EvE08'
    'iL1qMR?@GW2x%L}Ot{6|U~_JKZv$5}KW>+`4<QE&gUhyQsnE1I2w@%jPJyd#KQHNh)N<6%y!+pPTd$gkbs+`gx`ysqIo6AR$imfTM76qJ&ee5A%$*5@'
    '3UPVfIgR9MO;M38@E+nJx=t}S%;Kgp56KZUD+kXg?b;GhyvH}46)VzT45LMMXBU|R)S<C@4Os2*>mI+Jc6xkM2;>$Ae#QdBmDLY0j07@4->k`=Iv+-$'
    'hVkjHIZ5#=Abu6EV2eW${ru&7Z;S1|$YMKv%&oLRc62&(xn0Ib|BnmqvNa&ztIuzu=#B!kTzRL8k8dfy(^tdHUVfKdK6IY~JR8W}OYkf(W&s|8si?iX'
    '8NgkO@2nWp%|qO^1kVaW-N%A5^1PVOD~k>c3VA3t2cRt@Drr`7SQFJi-OEL}STFcUGcWCdIe=Vu1IHh}t;5UyX05}!TN&Q_pG6TK`g_{0<_jKv56kaf'
    'aQU5zVC3a@*l>>8yD8e_Uh^y$;T4Yi^ayk3;=Rqno4qWqoWNGdU#lWcBXQxrX?oT0t=xw<ld|_amsV%)!p!HFM&ej@8B75O1f*1wHLXfQ%czPviO;WI'
    ';lA|=>K9zicDMTxx+<ZR<>Aeg(PLI5plPSkiy8SmpIZC&`U90DQc#QL7R-?vqN)n)q5>mhWO`CnXt~2VM56`)OAr)(jOv3jC{>Ms%3C!@jAXS38XI3k'
    '!NFV^DXY;q;8ey^@a;X)U)f1v%ewH0?}N2|4uc~V{6hWUg=_pW!Cb#jWSJeG*-usA-_)NVngx~bF1?%oFv|ygw|si_iy{4@$WQQw{MSDji{q<bgvaW('
    'e08(R)yETc-TteqUpZegE?PHicYWbCUhfAcxxTFl@8{D8b@pM-%kA7&=SRJ>Xg+)WF#s`)1t$Tt_Fit6ax1Hi0zNrmiFJraDtL+J<3_bmvTTKlZOK+}'
    'pO`ZTmYFE6iwyWsCPUnmQhJZ?QZMA_83~P5TDyF?`>cjRAsg~W;Py}5&XUD{VG52L3F2<Kwx7W-6zI&>HQK<M&bGxn$*pYLDTLLmNPX4YTB-gnDi{%v'
    'rKFvG^Sydk(p)7KwxCqlf>t;SL-^(#;qP+|7C!yn)sILDfY7-57zG9YM8y=*k;~gzbjvLXj&D+x3>LPoFMr^xD?-J|u}`aNi*t&wH9$f9A5cpJ1QY-O'
    '00;m=YnxqPcUWCd0ssKe2LJ#n0000<ZggdGaBO9GUrj|*Uq(eQb8=%ZVQ^_LZEs{{Y-4Y3W@%?ZaA_`TbIp~_Zqq;z$M1QHQH0b)_~YJCq<mDB5phvM'
    '4!vcuH_n2+YrN~EQ5&h^2@v9Kax5>BH(|VMJ0S>^AV9rD>)o0E{P#B#n<c5p6p)nlV@A1xStb%_I&PpJo1I33-s+G*aH${>A&vWj&sfxb<G}^oH2@;2'
    'x^X-#j^sHIx#9t|+HmnwpF)|MQJLa`ViH*rwpY|af!3L;wWWL3?&z$HsyyR$niCR5ij%d~Fg10--pUtsO|9UIpGr$IqeF9s)hQ2fJsEj@fw$*qpib-@'
    '?{`}HeRj7ezn=ciJ=FGtj1py%YWFEw#e#&VfJ=qkCuc#WaSXyd4J!|?q~M1XcVhn<XPW;Sr&U%4P^*-lSDu{W3GVNq+0B)(uPCP(UM6f>W%PTz(EzWz'
    '%cyp$h)m>)@#x2(z0E4lU<!MyT~xgVt_v@0+lJnD^A*Mu{|W|=U+~v|e7J#cpSPP&@OCu0*=`<un2aw+es_3@`<~WbAJrx-(N!X00g2-kvR_aM<{t>p'
    'AtBiZ3G|i(3J=wsNoc(mkvFiwAiQovh)r=&XvR2`^WOEaKPNn*r}g{qG`bkqgHEqq<I8?05<Ae&rl-v@0@6IPgeWFB2p(gvxG)3^DhbPsDQXql)v&-Q'
    'kEtxk1SZ`VCfG|-<oRUyl<sUUY`u(ZrVXBsX-IfZVhmU?x-3V@NNQ*fcnUaO(5xJKi4#QuCkD*Oz{i~Cd$VNpdLkJks3*fK(XRA76^2g4gi`eI&HTT<'
    'E2j1zeOe0tjdkZcP)h>@6aWAK2mnHBn_b^}0@m9#000!w001Ze002pDbY*gIY-M;~O+`~*Mnx}ka$_%WVP|D?FG6o^LvL<oX=g5Kb9n82e{&<pb>RQ{'
    '6urES0K^3NdnHj^valp}mlg@oB&d~cy|+6AhQxS*8F*%}Bu%4AE>)7UeW_SypL22U%94DJqu5I9I90xom2*|7)Ayjhz~v*{d#}4^x_f#6aJ6#ms@sxw'
    'fk99Ic>VhQey_b=KL}&C>pHD?nw_yh<nF~z>`vpS+To$wirJ7IhCz=NLTprc{UwjTLyhasGw%r6>y64`Fo@l-+zxtb`)U{l$6M|pjI`cypM`<H>m7CA'
    '+g-2gemM&K<oQN$3}1Gf)>G#Q=Cb9Sx?wcU_S`u3{G(_dK043fhqv&V6Sg|j>_O=I_%HO(db;j~t*#5r?gS_Bs6T+tx&!E;89GsC9=|!K(68q|Wllu@'
    'ZnkiIm<ddLnpL}Q81r7>VbE>6VWaOt1DshmaN5(XcIq|`59wbR$L)4^VQSDP{OE@B2|&7ome+R62JirM+d<pyt_S|1ceED=p^M-To#XwWw;4qPH%fY_'
    'RAwS<Fk`-vc2`@kuRCEoeW4Y=55DWi(M%gwd=S8|GoqEcCB3xE>dvM*q|^6i=+_qiweP`uFTs~6W^Dlk{^A|jra_<GX2m`LsPCNOPbGGHm7TrB7=PoS'
    '8yr9j-#un`;A8ROm-ia=N)(3xGw<-Uh%FhPO+8p<*pYjJb9CF)c$wbY05mI>Dsiy6*Vv;Mi=}CLjn8lpI<Xh{%W?+r({P&kgKl@4&6ge_c;nN)yUYqs'
    'zu)y*)OzM?fOZ8oEWMsgbr5!8ru(~Fl@@GT>^2U*2B!eN7jY3v!!BaaZ2(4V&;v+|=C!Vi---pNKy9&Ar4zb`&=k5(9!VI&<0s0-KE8R@_bZ{>?>a5F'
    'IP>s7Rm=a;DSu<O{MzI4qZz=j!s9||`1pWeUcuQv!7h_Y90cvt3M|m|+v^>#+b-f@=|ozv@TbM}d+7FpXD)wm?D;UMO60~(ujj%EE*5DQ5fq{OEO@Gb'
    '0#;I*W(%{kv+(K=5aXqnW@gy!iT_~hxeD8OyI$SiTxZSdovj+%Z9KSUFMK07<eJVw*WC?{5fRUr4<MapZMPqH;KA%P<11}f{g#WT2_7Cg-3SPmfvIN#'
    'opuLZ7YGLb(gef-jP!Acy_VzqbkyCG7{FYOqSJdo@cKYA`)$C0yWWZ0<`^m;0U7#A3<ReGq+s*NhqDU=#EZ6^Z=52%pq6oPbkubpz@D|>kjgjZ_bt~y'
    'f~5=*i?Xx>H!#J^p!L*6yfT;k&2Iud47#r47ZE&_$B*5Xzsnmbc+Hm#?~9Jsm~0Mo5W#{SDL{HizphJ)^9X-F1F$Z$;`mnSuwHcE=@OB^hTE|A&~v&7'
    'dBg}-xL@76Q&5}V1rnX#{BCWxsWsmXIxN5WZsWezTI>?Mz}HZTVB6E?oA>IC-J0?SkS_1gbK7@4x7&{3HDGqmX~m1^Uj^P9-r*r{R07D_o&(?>K1zEA'
    'px<e1%b8Q#Mz;;r(BUA&mi#|BJ8xcoi)~$9{BV=aEwkp;#jn^W?_FK|m4C!~R~J8KA^*I;$^5JH-wvotXz}SUuP%PlVnmMOtBaqrjXSJ$`D@m?y7(Wg'
    'd-*=Az16JMH<Bqm^rG5H-|^ds#y~GNldq3Bev%AP<fm_i&7}xaK@!hF$onjC%!R3c^1Z9`pY+%P{2kD&zYjA#fC;lB&k0!DySn%@pFQn(Ftra)@t5!N'
    '8DrZ&V_zSfvQBVy{u{B5R_E&c;~sRK2r`14aaQ9UO6;^uNwk4K+Tx0FIB*GLfwge<@=)pHQL>b)^S||3`|=-Q0UXW<Lyj`+8GQWYJ%`qI{&6gh{Y!jC'
    'Dc-&OvPvxQD~IMPo5e3T_}MJM8IK2{Pi&4x@47JqDeDfN-@-u<f-F)#VB$m6g>5OnIy*bFG|S@9@gonJV7V1^gD_%*&U_kpwo0O-FJVtdWngQe(`}bu'
    'gV*O~0oKpla2cMboxVEDyKs@N@_z708~yYLVZZB6+D-auZc8!g1S0BSVGzMkOS3bJvl0mO=#^P|6axw859Vgg$*0E+v3U@26xnWUY~J0hZ4?lv?M>>n'
    '2L)pqPVWFl#(69x^XQfr(~rEtVrCKvLZ}@EeW&Hcr)6A|1jlQ9K}SGrfKmaCE+`zK1L)gzn}liGgzd~c3pzf%F6AnC8DuZ<PTqL|I#z&xcN&}ZW&x;|'
    'e9n6@xMWf11JknqX@X|yb@o#B+$B@c=?0uYTBJAwMS62(Rh-?GIApD^6Ge5W=iWXe@D1gUjGfK=F<WnJA)UPM0cL{|amro>og<9v0sG^bVbXFXZYv#4'
    '^-s$StbYQ#r<@?C+huJbftEomno0+P4%*%`wTHv5d&0cf?M3AlfWQsek<%~FPq8RI?ZQ;gK!k0hP=LD9GJA6KjGz5KX7h`~{>c+I9ID;JS_q~sl=naj'
    'TB~%quz<7zuv8pFBpd1u-q0xCngE|N>w`fY2R;k@brc$JpK+AYcjiXQ2}(nCjdZd&Y9dzi!%Gj3JFs+i4Djp4<=M*8)T%KstS9XiCbps|g)H*E0T7zI'
    'HDoiZfNCqMBB}j2G?z2O*Q1YyQp!pML#cCzxlOIE%;00A8|{nv-q{ntig^b30jq-JI-vQ}njg;1_D>$M!@!Tr2f)w~by`nhhs(!6<U<y9Kw5lSmb8K0'
    'JTqo5q@6X55--7-pBF?-K0{y&s-iYqn8kyc>6GwdO(n}}pW>0yrP9dSV@m7Pep2Elx=EWrFIpGFC&SgVjEFWAn=umnQv}^!;0F@siwVplx94%Vr)W7p'
    'JF9QQlo&aoP1a%0gj5WtiO(SRVm!1dF96i-IzEvCJbs03FN$Ccu3EPSAso>dwOfwgAlp^Y{?dkn);+BhvZv@I5{LsT;ZvqCHHCdGB*4|!+%0%45m6%N'
    '+|=rBZM*SiZG-*mZ`f|Fy1^Rtt+%cCes&{WZHCz;5XhY{LOkVu3d`kBvXf2`V=+5%q7`T6G=}zx>+-lt5zUP=T7E6?{9*z0YzsYug&EUN);YDh4qW!g'
    'Z7*lWR(c#yRL)XjJ(eJwY<&nqa)c^s`?kbVz&}mRG_|myM!$MpfV7=E&1r<pM(A>g8(LKQeK%}5Akvr|Q%rYRN;H7eH_t|i8Hv2}%IvIqm=|U<q9oux'
    '2_q?OyF~;?qix!IO0%We0+J#dXBq)b!Yye46wGK=LnFucdN{eL@A*?%CIthGTKyie2`*w0{U}Vx<<w>?Ga!znzpu>1?bVkuV$u9E+i;^+==F(?O(GBJ'
    'j6BO7`F8aTirn>lw+zjCAOV3?@DRu{V%Sad6nTEDI{<Vl7I0n(%t>@9D5nz1dO~wv<vXrWk~xANpUTry+<)9?jfiXgOLn9`v@nLr=Zi>UNQCOy(kaZ;'
    'Dk%FvQ-sBn8w2#&5R>`rogWZ=!Mz=h+uVg^_8<tKisOC#y*=YXywV3uA$R?0Gg$nnhWow;@F`hopG}0uzfgCzNRT<4>EYa*A&2Q=YC@@|Rv)Z4ceAo#'
    '{w`~)9FLNSiV`nVlng@TAsj0O;-&pctg}fad|L#j_Cbe1V{kr)R#A<wehE<xUIl%_?8eTu#vr{0j)~@>qda@Cp22z@-x8F+{^U5KU3*&ljqS{wuq$OY'
    '?6W`pFG&-EqtPH|x&~2Z8qLl*#f!@fZP9Eu0Cj)#A)e<7YeHV9Oi|kHqNmRkABOCi(;WcTn>J8fk1&A_Q63@D2Q);NR7BlQo>BPSO6-J3Zd{?xOC~5('
    'mZ6$Am=wVzH5Z~|Fo=nV_|QEra{&dDc@RvF%ZCFHG7JSEWA%zUPCGa*d%jPKm(|?6UEQod-mLHJH@Ord>}oK5JUD!2^lgD3b^6RLTzI&xeePBtJpM}a'
    'ZMDNh{54Q7w~xkt6Xx_7r>FL#XnwkOD5j^I@^X8>(|GIg?*3Ly?K;%}Gjfz^+vC!gVR<xYj!nus6UuI4uSjRKQ(b>!vwp8YM>pW22}jW>IoYYzfBW(G'
    '{{|hujC>Wv9WIQPR%ZAMnX{*iXY{Fn7rXt>KW5vG=d;Ej?hj&CyzBX1)N$J*yOz?t(RGSZQ>&l-_dnqsZ~D~l9Vcv|Eo_o*uK}U#YW4;PWi-r*6+Oo?'
    '1QNp<e)Plt`@jBz?K;OyYVNEEzl>Z2x@3MgeSR)*8+~!YhamjX&lxw*vf@Sn3UbWw0Hq!2M0SQ#*|DPc(lWangrFv1tb<0_$F~?o`WKcmr2p)O=5f%a'
    'F00H%mP%bcBr)tbbozqgX2dablVBC~tMmW8&$ce#VQ_94o?BL4WxJs0)OOK5^<Z;rW4*e&!QO->u;tn!MK@z<mMKK$tx3v}l4I~SW?U8cQ1G5|_sFnZ'
    'Xy!AUK$<(c2FtGvqS!k;Eg!h?vFrMI9Z_dp=fLfblwE{4xu_Z{^7MOPn5{t=1+bLB!^fk>#^F6WJtN!TAB?%UJ=MafoP*$GYHa(A3^Mi&>Kk7W2;oK2'
    'X^wIVdHILq=c!0BB*f_McteOOP0*pL^|uhxayyWB9+%Pg1%FMA?r3K8CTw5+g!xBT=RY4XzvEs0oe$LP>f$dz%DK9D4@g6+<6T{RYrxu<?|Z@(`LuKS'
    'Pw>mh<p(YDoPO8ultv)g3}M-bS&VphBDcq!anKe`o1k*CmMqpxO@14Rv*TrbMVLu#R*H!a2+>TlbNSEy(Q>X5mJY`cNLHriC&C|~bT?&4*l<LU+M#@H'
    'ldRQflCg5Nx>SHMNxq=dp<<{wVx&|}7)f6wSx?OAnuML2qNhe6XI7t??6+&s%`7Jxwfh$0U}X^6u-77SVne?G0!Oi69STAOIrsYKdkl@iKROm3>p@2X'
    '8?Qq`Rdm%un8u^+bttRg*qWZGlaG|>&Pb0*YGq;4CMosCIn$tRI{>Xgw4CXE9FRv*a*CCDk+_J<`ob}hi=Y@J^q#~tR(x|~ncaD7r(C)=(jBH@bI*@!'
    'O6=Y58qpH3LssSfyjZ5_^PdaNayB@RAX}g3;i^farS(M<u!-U4km)h}l2F=;fP`~9Gxg<?$xStsdJ!1&dx;P^TW;5nG>Z|ae3Mxc@`zKe|JO8~e)7Gm'
    'i+2;YB{mL;#=A_|XF!0xI{&zj%HB*&G8QZLK)j`Jz}sx6UaGJ+LDGfcuFikvvo49dPl4yfjBFSW8kJE(Sq}2sp_JI>uCaFE;L@DmH_s9q@LC0MtXDLB'
    '1H!t;AAuT<%9`EvDF5s?ws|PQ9WqB}2B^frJ_@hvAiNe!JOW{JZx6PTefG`|7+Ph~P~kjtGv32wY1f6Lol@v6Gi@>!?&NbQKdXU2G6W$FbLu($Vv)X1'
    'Gp~I@hdSM@6(cPCse1~0bn}c}sBCTk_=e@1XYe9A0I}=a{I?+wwY)8&uD-<PhGr;rN}Q6zR}#xvp(i3L{@O9|>zChJXU+SU@6_+Jo%>hke^Y1Mjg9IS'
    'EA9al4ltW#+wq+v%u(5OpLy<aiQU`0y7+rmzqkMP<#+1O6+kcg-VWMMmxs?|j6q<Hjz5I6JLnSO<f$?de_6!KM{c~QJeVk8ofBegUu}`04W<ynw@uhr'
    'pu95dOzpR*j!K9SVym#?wdn-&*Ws+4u}Y-^vvgWKIRyHHIW4oWq=cS3Z64Py!y?VW9zq}bGS2|vmMJBr;s?jYQaV6k?~To!0woT#$<GiivxnK{aS(K)'
    '$DF;uOFO%@yPIznlIJ{8rS_Hm>Q-Tzb2a#0V8ci7pE7ffmvZua)qKmCcc=p?34xg_jfUnSZL9*&8wo%GXd>n^0o=M=r!j%gyI~sq@KGgwVuSzZ0H}!$'
    '9H^Fs@mYNV3se^;;orj7TN3_q;LK$C;TbX6X?BSI&lh);awm@OrnA1C%v!$Nnr07aE|1c4*ix4Ck{+*IJ8@fs*bG*dIVuAmlRpe<q^(6n>N}XqSA6ox'
    '_duAq{GiX;R~J7;8H8S_ux7_OB}wGJdaTH8;U&<k19AnzAVc<y$LW9iOBQ!P`F0qHB|f~uRqv;imr!{kMiYdym>ZsKnle!QWS$S3Ql4eszzC>Rq+Fs9'
    'cg*!_he02`iXjEi<eH7e*S-?4VGcM}V0|Tx87!Y9Hu0WwQa&y(!2@A$n?Esydu-AvKYVTWSx5CUm=oxim*jxi#01`@VFhPe(0^(KEXO#(Tno@jXCW(^'
    'cFo`qa@8)%ku6c#t1BE;L_pX4>~Ln4Rol-TkOkV@$0&}|%1mcLn}8XxCy?VhfzmMiTXN(@7&#l@Wyn<{;C_o?=Z9U`J!cRHeCOsE$a*ced<s9Sn5ToX'
    'pPh2g2%ec*ZFW2o$GarRcL#KCxR4*KsYoId26UT_I6ka%`9A#64X(~Vh~Z3z@GpD^J>UZm4GceXB#f18rB8o3U?+o9R0E;`C>9{px={p_2=suy;#UJP'
    'GDG5sMozPE6Y$6s924M?#E1=noSD|t6dyANYwIzBBMF26e(|2UqfOS6navki@4yVp;;)-3nG8or6j9yon;wVMq%P(?wMve;GY%yZg!42589^fSZvq;Z'
    'h*ZVfP1WvH+A9hOk2PSYWXq;DYe>nLn5T|g?Ac`Aw<$Kd>lbA^;rJyx?AHelNapZxhU0XO>z5x>)BT&fV+KhOE1O#7PSavj;X=);^Z(go>sRL=mU3MZ'
    'If)#p=qPtUhj_2csYDuNzNFJ9dWI7uo6ZVPt(Rf1uUcu91O-v7F?cV@65ynkDm9-yXE0UUQQ&B32q>8Khq6)L$yX*r=O3G!=l^>ChciBw9(-<Ycgluz'
    '_C%hUSEp91^^N>UH)Rl%y6nSHHzWJ7o8|PAP2f;v?VR(S2&C!p7Lc4~1@-;Hb<Tb2foGbfDgV5`VxIS7OboHaz$q)%&pg*8rdD@C7lgIsfSZ(I|1P!K'
    '8yt>m)!f~z--A|UZ_H~|-`~Dd+nrk7a-X@~yhhvA=HuquJGH6RBsK=^SNR0Uy0{08-8a^2^(GFNhF4y*la1O=b+@?<-B1Xr2pb*UNj^Dz9!$g>q36d#'
    'c>9H5VG;qTWWP*`lJnO=Nm65{R_|P${|e2dw{MT&JJt^Bjpk#~$r~N?6c%q>yN~roy;<F??_uW4)x}4^2)(?}r}R&jeu$h|LU~)%TJ=ujO+fOktBbz|'
    'G4az6{M;}tG0W>CR^FuK5zC1s;=@^xl0H8VKGKV0P*Di&lVPM5_nCu=c7MYNU%IhDQ>*1NLlpRPpKYN4@3C?@k817L?>v}V#lQ1f>^AO$+}XIF_dAw>'
    'm|DfZ$KvZqOepcFSKGd)^z8rd{G>atWF08GKWR_vjcSt^<9gu4BRJ!BV{3!jZ3A%~(Qao;^taR1`<rw^^>yH7@K-(~uWs)MR_^rrBc`%f146k`-F+LH'
    'y13y^c>4J<Hy0_n6O~-1<7n*~EAW_=!~s<p>JHX>-sK16wEHeA!Z!aUef|mScP>8!(GvJZhqbTHe>#9CSLYv{mMWFX)E~fkNb!Cm_N;kcWz2tG@KcVP'
    '(ax$yDQ5ZLDXDp$rivr1{J7C`L*4u{ud8xsNHeuL)bKJ%nX`%wYVOtuy^f=<HI|@cflJQvRi8qRW*W=2jLYZBlpRnlH)g`<D>;^h+=N&&l?32~Rpun9'
    '=Fw2tynp$fZT89cHm@$;*=KLSKYv<hMbPF-W3=Ouk92Tm04e-gws-|C3DaT)mDZvqqdZIUaDJ9iR-k@#lAqK1CRle4pr_ctECAEj{v`pft^KR>Uo_eF'
    ')y0oCS+TLJ2B_v5KqoOc$72l6uHUB3UDT<HT*CpZLbr=fV&Mgxx+Qax#^I-8jr!z!m%m1~lEspoL~!9RF~@#Yj;$I3GyAGWwi~#?XC`cx__N(mu5K@V'
    'MBfa#MW4CLRFkIs+7cZR=Tx;4!Jc1T{1Uz1o9yo97O0|QY~0G1<fHJntM%Z7pFHc-o`w&Yq-}9-V^l<&eAUsG7sb=;(2ZN2YPXB!CPlf!2+PWK-Pl#0'
    'jdF7*MYAGNsS^Ef^ieC8RS=c1GUckQb10%CcA7nWly#eJ(Bz<NCpz_8Sd=m2Jwx#TOPh&`fBi7%_2c4`joMbNSz{ot+}*s#un^(!tA3q_<+M7NANw61'
    'R*GRc^s6xL(?bg1@!|8YoeH~;6}iw`hS5IJ)%m}$`0D&89u@cU8P<Meyn-Ph4Vv@+x<!S(=w<0i!>UAlqUis`Rj9Rz;_x)7(#01=dxy(DcD&dqY*_&j'
    'g7)UlX+1!Qye?kFL2mFjzxhqZKOw(?$%nx))t#(`VGtGzVxvK5=msFlgv>nw42cR!SGJ;<R1uRp)khS7r`V&gC!CX~mwz{);HH6u76%c5i#tIG>Xonh'
    'Zvmj#vrj&P9eL(mUHl0JMS&dFx%>q@>TsV*jJntwdlSFG{#?F)DuaWo>u+H65aUuAKwO6{6EMu6c?vloG7exRE4m1sv|t){w$j73O6W#?*cx}O0`i^%'
    'f4i~cbrH~_LC=jMIHMG!w9ey__?Y4d7t~^F3Zh5Op^N7;Q)bUNzZh&~JTi*wabG*(jqFtV-+Op!dKFQVbPWXQt>9RORi(+q{8a0|3TO6nIDRRx9-Y4b'
    'em>rX34FY-KDUqel{_D>wpO#so9giWf_%J5jbF{r+w6S$OFCk3p4QVN_WSPX9pz!qck(K_qb=OFdHIVT`fJaB+anf`#zlPc9(+ZAtf~O=gOO4G67E-g'
    '5z(~@BJ(^)%6K#dsxi^DiB6}6(vFiVh4!g?)DiO1Z?%vQ=`%@oRCR4OV{5W_-38X_Nz{PR4xk;@Q=6M5i!KuR7`F>}@cB<qRqnu@<LMw-YeF(Pbe9qN'
    'vw6u<4;eL)bTZ#hzBHZ`fpCek_jvjs#8<VSrCCc!OPhZ@C;4clvzUQ)Ru)c5hfS>->jsjrXzh1oh;%x4+&nCk-FiB;`jx>ctOa+ASCfKa;=D3w3a;9g'
    'YIR#K*nQo0eO#3)i`tq?rm7*1AC@R{+fs#8Bb!sbLpGS7%@&Z#IFrX39qcnd6N0`m>(`YaEjF~PYGafog}`LXU*+jXoT<X%WDR+BdFaXiaFcCaey5(l'
    'QtLij9+p&vSqrnijvB?|i|zUo3WYZPspa?-WW(h*y?izh;JsiFw%naMDM1bOyW8^N9fa#N2pRss>F$B{GEKF7rTDq$JN>8=#FJ=Sm~bYGva%xX#x#no'
    '?okk)8l_Kfq+?TQ-E{b*yl$bORz!{DJZ@X3w?<{z^#aXGF=s5KDkj41u|3E0sT4s(MP>CLL+4ofcOzLU5%`3h!b91b>S=>I2-2(HE~4&&mPAzUu%IcK'
    'd8tE$gz`)x$}-FLn5tnnVA?4x>a_=yv9H18P}aSESWvQV3eyGmqz}rh+kQL<dhnGexWb1t5fi@X35NwSv>1?gU5SF8TLgxK3rlP8JcK8Y*xDLwQHc~q'
    '@e{67{f+W2D4c2iezkrN3-~UJZB;dk(1pVs(p?I6w6O~FXHNuYOGFXi{^PlrS$QTw+04LexmARdk}<N@orU41oL0>&88zOx%1BB*N~0iRFGO*AMBiow'
    'q*2jN^O~{VT0aiPGEmy!lA|j=@cocxKQ%SYJ}<S*sxdQQ=|*Xtd9o*?=}nEQGo&EBn5$fla)wAdE|<%N4EyIz)dQBlap?|a0{>)Tt4wd1t+I2BKUhuo'
    '#Y8jT8lmZ$dhB?ba4k)DKC9|#2%4+ys+Z)bIwyNeG36=xF5ABR;FNuRaQRXE`>y)lVph#e)y2|?=kaB_$s1snOUoi*Qt*qPc{=fnD&pn4OLVj|aKGpI'
    '<-DqGc{D1qcF2>S*0Lb|0wafk(ur7&uP3^OUAq`Dh92r9Y%fUs^D;?+jZvy*StflF)7o}g9S<wTWhtCx>xuB0BWzdK?{C)gvQ=|bci1+OzAp>>jNdq='
    'n!tjs%#R&fN*$gNdy-#zSJjN<T~$(fpks@5U=nef?bKOuOG%G?6Zl&YmU6YnF?Ju}0YH-vT@J##Q%yaJWN)+gD1!crHu{jsK)3rS)g7)^!9fqp&!$z|'
    '6fH|(UDeJrc}}&7qer0!G70>JR3U=3Atv0)V%(Xba;;SYs^vxn&g|LC7V>4>?U65`VCB;Cl5#%m(Ly$3iprU?UTDl_7{Rc_RdAZ$5OdfW&u7mwzOb`Y'
    'pf4JbQUEp03h9@EEri2vVac}4Zih%anS3wwqGP$WkTN@wq?b&-B}#$+YwrjaSX6gI)^U5Ttq?$(#(I(T$+`(ya5)E2(8V0VI3Qr)EfD1;t&EYGII?Jj'
    'cVtVsr9@_u(o)%c8=~jet}V5<HL|3Xov~O1KxI$6E>$TPQGF(AN}!9HQ@O@PcFh7IljQx6qLDf;zaDvep`;B@fQ91zUeLA|LD$A?%ovU|$9nB$lR>@8'
    '`f-}8la019p=mY7+W@S~v=c*@^$!rlRPhrbN)<r&STRecQzKk*eGcf|v%``d{FA)DYH{gUA)9!NEQd7hmuD|=Yl=s<s1>@lwQ@IfjwtY!yfNNzRYeZo'
    'UbQiz1x9~yRThrVoMgNm$5yI7<9bTAB^S$;8&x&C_j>2kUpjQ#Tw0U0V%D*@<Lh-0D7}N``7lV7qOCpvL~7P{H>+D#G*ZpA&xc6X9$pA4sXc!#WYTQX'
    'zqjb5mJOZ|p)yxvJa1s3X8U<9Kg#fT99WndP49prGErzDclC^lDU`fV^OUI-$S0316rT(m>LhW6`Iw^1BILJH13b<Y=MUbnQhl?=US@Ye0NJ}QTm@*P'
    'NPR*{D-598d%M0)HVk}H(3QdGjbXfY&7h?UXKq{7w?Sfft^z=Jg5J8k^>t+RpKT`s*zST<L3h@AQF47Pdcr7FP6SQz{u&{4jh8})k*mGi3}nF|hhp8y'
    'TX;wX)oU$bK@jf4um?}-0dKU~>(f=`9VgoNqck+F*7joTEp|eXc5t&`VD3WXy&4a*KE`eC9=5w2$wA2-qPkNva^rR7t9HRJFClzieRR|f4xBEmhv*kp'
    '4SMPa$6dF5<ld7%>CR9fa86iDk#qvzr!OyMzpY-;Ziz(|j@Ui%B^!^Lw(kVTNd+o=CH=0wMb(zg7bV=pd;IJ8*OEe4;yv-*_9D~YtfhM;-c6p29@gW$'
    'GVB3{)&q%abmd|8hml=*5ezBr&6Jler`x(FtYEZ@*$`g7A!*?oa>B|j6J_2?nPZk|LA9Fnp0`svmIMf!?r@_U6kp6o=xEhWjTr%2pa5$}1mz0a0`QCC'
    '3gDF%Z8}UxHo{^HlEm^5;?U(6`zmgUB=C%`)y3w$tBb$($b<3IxWek4tBZf25af%G9a-h4MIr)mf;dDgY47rVUvx+V(bdB6*I!gv6T{v5X!rbSYpqbS'
    '#2|}U*(~9)Z3lOl>yfjcBW5;%&mpvN+XXR1X4eJoO2p0I`V?#F;<zl%iwosA(Z??d+2`@oCXTA$!V#=wI|V|a*>OXcIq?6$*Ko(hh84!I++eUOv4I_w'
    'NMZEQ4KQ{SzO&kTogI5|2N(^#hBG~I5Am9YR<a-r<o0MuDngDx#wP+8&=lziR-R%v&*XxKtcb(@hnr{WA;)XIX&1MGqs@(BY3-~2SAml;g?KaEW|%J8'
    'y<vX*4#5iBb3>4%_;aV<4?(V?`yttJN30U}-hGCWx)-5&I|4RCKe&`VKxJm|cA%&QfT^&}L;BI7AJGX7k`!PezT0>Cy|qqvTEds}U;H(6zdrCV7|;w7'
    '&moHH9og9!eZcNPH%@}|^Voa#=xD^{2`A-v*COm9=f>jhUAd=B>;@mO(gpaphs!K^&<c8e3}|Z)XOd@e0LsUZXAVRxX^|u(y!e>+dQj%`m5|_T2;HyI'
    'CRIcTR*LQdXFPzV>$EFLd_2lHPPdzaJ8ySVHpT3ug2(x-i(5)<go3y3W2HG`o0Nc|K3#nZe`h!aryv@c5#+>n`E*XE%3GJ;ua3`C*{Np}RPu9E{*bd$'
    '+JPI<{WFx5@?vsQcx%pLlcHOh9F=ER7vHL|Y(9#Z7;VlPE52b%JSpWRo>=5tgcX;xN|h0LDYA!*Y^1i}L`0n-UnS37x`VaH$bx`K@-C&(1X$DT1CRSZ'
    'aRF+I%@;@@L@rmt-t*7xP8hUY!nEvJHPp6cc?mJ8W}JMIGM4-xRI|`I-Ur2y_A0lMtFkfb!S$kO;9@)=?_`s{7PWzuv6REbUlfKf6NXPjme7&wBhzxp'
    'AV+L2qy>D{zj-D);J5C670uqrb$37lk6eCN4DBG6Oip%=<w&F&1Tu5tD|L=SSEW(u0TQF2t|~b@i#)%@`7}S@9Q-tKta6G+d(VyaflH6f)etj48Hak3'
    'cS_3vqqQgc(dJVuSr$1n!{#b%hZ6eZ%Z~whTbCc6Qcp3~<m(7=8wBO^78N^;6wx<VtuIa@>`F{m#V;P&Bd0cBVOx~H0K)iR@zGiH(|`E%{Y_TCPnFMr'
    '{QTTW$rDY8pHf0jR&0isAHXWQR~LUt>4!h%6$!tOG9h-#^XkZeS<;S-VLhD~{Sn}bwdm!S$HWMy=!6nwkq?hyuE8ODsJd?y=jfyKB|e~Sh-3sF28)r+'
    '#+v8{wJY<OA&Mq;u4UFo(Ki@GAZJLS%f%Y!(9IBKMIU%mk6(6P5e#5}(maNVcx~8Z3M(P&GD+;M(8V*1C@f6WDc+iAGDTVWuW(iYnk-Z>dj1zX$l5>L'
    'VH?%@eYSV`t@Zo7oc8wRyI8I7JAg|UKio8KNaCgFOR}pnHv01x6}M0v5)n+&qw7_8dzH}nw7TuY!Ga_>-;0xmX{SY&Z-i>R=bA3`T4$!(w#Uy6T3ctO'
    '+VMZfyxss__-+r)wDM*|0$j1l2?*5&>9HAh2Tr1-D*Rz7J6F+zWwyHG*TiMzXX~U#U7NAS9_IJ<D9ISj`(uSfdjBLA$oV!qxFjJ0sSv-X=Z*W9Kd9eB'
    'Y2z17mfT6yyL?}W8V7k;s(}lKvA{|RI>`V^y8V@#kVZAT9xyGS6dg%8N@y)s*uATZ|F*-{@9zT~@SZ;`V+lw1&gHin%1S}6+2o6*^a5a#nIkvN(x-^*'
    '>UWM%>JxyOoCnfQrGLfUrjkWI58_!O>sWmUJ!$B8z!UT2vv)oOf@nshKPf2;JVhlzZ2#@YKl)pB?QEy<Mz#EQ<Bb|150JF)0eHT$fBEeuF}=UpE-`!q'
    '#Q-6yl07TditmaWHbf+En@g)jy6Z$_Nbn-pL`~8}&d3>%D3Yv|qz!&~2e8fapY$k&KLCxC#Q~blBFgAL86an!X3qv5>t6n2dYea#MY2&&zIbm&-VxO1'
    '#eJcpe~8(^0Jw0=HWzN2(=@SrLhQSt@(C$B08VWH<Hs_>eCVr-k6P36oZ$eytBW5qp3lS;YlDw0Rq$R)IGf4p=4NOAXqw*bcP>9dWyr%No&UBkZ6K*Z'
    'TUb7rl+FzS{Vr<gB)8d=YE^OMQn1jFvv_FOPz;|*Vmis<8Hp~M&5E=hVe*N?06=Fmn+PkY&+9i&WJFOI`H;C?kjZqhXu?(5?Wx(7C3eu%9;__0!emCQ'
    'QtCa{N=(DDHQ6IaiOkGEEbh#BG4*NXPkKrVucxiiRc%^^6vAo#&o18&@XiD0092V9Q|T;HqmP1)s;LK&swljACA~)d7g)=I#7CY$%;m*OwxC0%+(|;0'
    '^SmX={J8D{+7cRi2sW4h#CR-ok@MJtM3s+FL{IEhB?VyOkusd&o8e8<G3Qa*RH~T+H9f+5Ah1(Cjxti7H_>O}AwZxlHZT7f#B3_ASK{`Smhb=qktS-$'
    'ksVzkqQ<&Zb<Tg&7ea)n_tC?n-NPE`emaQZSS)hVCH7{TJxpi&s6^Bi1ex;>PDRf>5@m22iUVCaVAswHTGT5O7-<nae8KUf>tq7isvmU9bGH};PK>>L'
    'mqi_5luye^9B9;od1|-&CLi!l;|IId9oD>GV|U2Rwcl(u>a1GdV9m|uR*h}K7j}26_7)SBQ)|2W)y)&teP6VOiD>eenFVbKYuSA_8c6qXu`pB6uZA5O'
    'cjk?q?Yve{ZCvp+C5C0e7Q><hl4LUd$Hnj_*A*y%U+N8sMx00$h}!X%dl;utnGA!RVP{qFTOw%GpF8st6ekh!Irb|5X8g*QbLzrkt>KYW!9q>uI!o>B'
    'Yus5V{5ry|FeCU5r%~B37tVeY1AwJ{L708m%WMy=a8l`a;vh7_VLJ2ItF0j-q;l)4D<A1X@yj1Iv3eZoR47EFBvaf8`iMlViY_##)hQYGh@a`H-=kA9'
    'a^vgy_~&uL3bL1#TMsJ!F%GL4u28(8#WUD0tyI&HlN%<CyULa0;>b%GEr(T{p_?Yjz(3kN><XZkr93-3b1R#rtfmXkVbZd-qh+I`MeRMUj>O2(W|n3P'
    'nE{4cSpO4qr!4tVcie7w7qL7E9Mf_Te6NSZrau6A3)6<OYs$%SR%1}poB-G>%8e@@du_ydMC9Gto13)<`Im1P-D_zPb0RHbjvZ6TUPlJ*rJEu#g{NO}'
    'AR5;!yoSNsIT?Zp6||g-jWFn=7m86%efD6S>3C($l3B4OC1B?bK!UCiIo<^Tz(Hc6!~CNF??dihzK=4}uVLe|<5It4MUttp=aWm>!`0kNt#hVM;6N|Z'
    'yFU4uzRTjlDQM~3JPm5*WK-66dQogO-Y@@fiE>7HzO|C&EYa2T*`d>>f1|EPAIf;GWEp!h<0kWl*Eo9Kbt_6nMUs=-@!D;Yu;je*OW$XLZWnABg3ncF'
    'Y*eZ15n1$0)@wSHte%NtQH}8|0nLj%pqW_q2I*T-{(Q&WN1sz7Cl8;WFL`@xp&mZd{OjK>yFChQD?l6RAdLVlaQNE_o0l;;BX55WT|i5}dwTl}Z8{^G'
    '=H9kEVv)H&<yCRY4062$tIW=4!cx_G(uv48)C7wW;=RbdwMTj9iRm}blt@`2ICy^BI|`6wP}Dafn0S;Hv6oK-b2n?Am|^f4l91IpvX|`|Q(LK>x{bp_'
    'Ej??Qo~n<A=4*w$`;7<UsxzAB{mqS<{60ETJh#Gc8og=VvP^K^jZEat4QoB6Ng_OlEcW6q*6I&>eGJf(US};#k9^WyPq+<>G7Jx8m~L=Xnwn5$9EDRl'
    'n`xaozN}^r+e%-tLXH#}>A}3Z^SlWc7&Eob7g5R)N|v78%5|V?Y?c;D_3yY}B8~@R$V72fzGI3f`^9eyRg=e}C$G@9&{t8oD6KZXpl%CqGHP4&nsBe+'
    'wrCZLC)yj0?TLtTZn+;z1#=-|*excgG5=gNGvBmfS_v}6OgR#7HL4o|R%7UoOgEx>LNB1eiw+ZAIaQ0l%&PLk=(=^2m;q&i)Zz$(U}9@{RVfB#TK-^z'
    'zCpD$N1H4Xb7fZETj@FnXa~2~(=x!9qYPr1H6>vjaDTnYc6J-<wY@!t7Zt6{&?sYz+Gx9>72ll8L$;YEGkI6yMGj$;Ne_zCXJ|QwY4S`lsg6<7We-`F'
    'WnM|z@3k#?oD&qLN9)JUkp*gUuFDjN&}%1`rP$FuDO^T!g<2(n(i5wDdv9a;8$O_2RDSV*O;hTB=b%-x`8jY!y_FXO-u3=K18*{#l^0wuyHivN;-$i5'
    'd9bWe*8ZA#R$lPwSBeHrt!_0MZ?OFxR!#U|h6*G_eo(V%kY=N>xN((#cAPL~^&nf^*<S7^b*Wva*3X3Hfd%heu-*51om$VMiv48sg7Z)0&=mXjMA_?{'
    '8+b?7k|lnnthN_h{Zwi>*<9HHjw5hZkx8aV0rzUn>tCTF?}Akf^EkKBDa)FuC6Wb4h*~+c4IgVErdrMH+;Y=4!7C$Hj=(v+>Vy;|7BrD9XJhiVLzUN7'
    '9)MP$Z;ZJ7gf$zDEvrnHLQ0X!xR8Hl&8tF+E1vTFDNq1n$}Cw%zq_97!_$~~+7bNk9eQqr*+y{(>y3-FDkarOs((uQ5NS!2Z&b(}3nK+h#{fkI%1b)4'
    'FL0EGBylOpP&3RX2I4$DB?Tpm5>HY6P;SeTjdN8ML7Je=ydv!{*rojm^VTf|8#&St$=}^(^@hxc+1v){qG=QGN8TBwr4i`cW8aa<59Qbj0k(swlf_rB'
    '55nuz72w43uGe+H90mFf5V{j}Okn`-r$KKhRtQL{1Kg|CYr9oYRIxzT9+o+rq&R^1cBV&@-_XcFF_&bk#*l@ql{~SVEU45?W2)3-&M4ZG5qDCBWV>45'
    'uWqI8;?Lgsfjas0hJb(l4WcX3lNtO#r6^2}Ybz5Xi{?w44pvmfviVc1FlL$3BMA*Cf3)6cGT&`sR8r`{FTQ)cEX;4L<3%x6*!FnR6wj|>+dOn#l$PKb'
    'CDawVsC<SJ7Z6gkqqrw@`3s<481$g$lQbix&EFI8?_n>Kpn>o6=wdN~NKM7iz{<pMpeyhac?a*!l=1k>8q8a8VB)BfhU*jbaUKM&nFJIA9}5xq*0&FW'
    '9?FdLssW@KnGQ>r7CK$)`ywZxO0Q&V!)Q1n(g&2fH^}TvaU_<-GD+G#4xPRvo3_rV)=d~3PcyI0uYBj;9V&72<mMTcN#EQ6pbX15&!7pY7B-lt;w4sf'
    '9#zwsY*~pELEq+Qbwe1c(=;%eQ$b2a6Cr|kb8ipS7j}0Swg~MtwGG@Y;oXsib#g2t34_x`1y}X1-q6W56;=1COu=d<Ci9sG<PpQm`3+*CvbxV<RU%q1'
    'o+U$6C?$DKHUTyP?OPqM+lB)ma|~!u>O2$1%g3Y{rQwYwZ50)MKc;ba$~amm`TL^9Vfggaq=fVO<)MO?YlN`bNz%3HJYiy{k%`SE6HP)AX7V_6T~_P|'
    'fS(6QwS0QV0czxzYi~7c^$ivc4$80qw+9VM6&MaWhyNVb4`Ki@-uEtYhaFx@1SwfR41z<<9CFfxGnpM%$(0p&nmJ~Aqmmh^GGL1)Ubz;&job%Y4f|v#'
    '(!h<yT&|SFj!epyDDH{)wFsji#zcY6qmuQ3v}r#p5t~^OHj-WO8FPL$wTf0*B%o&IE^xsLOmMsLCLDRhf6jYQVJFsB(Tfrh(~2aM0-gfz1NQkM;C94j'
    '6XB=UNi6}f<y2-M;za~xWq|{?3y2NqgeKoM!+W=3w+3{L@$0G&A(Grw)-cG@`Q!+%$uqq6{DfY2*=4E2=Op?miMNpUTZz9(q34EUL%SD7y(J(+_km~P'
    'gU63y5&X`CVM6aSRtYnDEdx*@uFCx%O1JPMRw;=dcyXs#Xl!lpYdlIwUv+gOd+}7l#L~-maVc9Eq<;A?%Tz7_h!M}x6k*30z5EfCT{-_557PM=Px8Q0'
    '(p(g);3cnr6=Q*x_ZaaB*7`pm$qsk|Hg$sm%%0z2Umw68b})q>@a(g9z7L#=8hjgry?;f?9~a+6#ro>vW0|Ghy8QL)?8NPv2>=(rYKd$PJ<Wvc#dJ~D'
    'I8K{mG{iFWBkIpvA_)~O*eLXu8}cIqmBwD6pxZLEcr`PQ1>G@w>(x5iP%9Pl3}XSmwBU<vo?(D4N8(6RFJRJyb;(^DvV0v^2$dqgoXArsJWrK}BbCf^'
    'h-EbBHxk9QY9T`Q7Q#CMpG)tSb?2+QU(kl70aUywB5cgtd(GN5Fp28M+qNkdM{p$Tea4yc_8H&eyd`K$m~K1#AI<SK=As1sNQkr2g0%;|a?}Fc=^i-Q'
    'psbY`jRSdiS$8o=TPn5CgVP7B7S|@sE!gi(z&<;`SglbwahPjU6h?cxb389#)3oNN2Mo5j_4Je?^=4Ct2RRn=gV^!{@c{W$ZiPNh5}07s3rm0Wh@Xhv'
    '#(tBWA#vwg-7GS?a{{~BaA9M-KAx86>t>E-^B@SHa^(Izy&z>0j?Qa#ax3lRZew@5+RW<#o`<#=tQ>q<i4TJIsWm=TCm2E;3F114OsPy_Dd~#63g;c-'
    '{VuTbRA%AtX9O3N7jGv&4_Vvo$DP|}vqO7?TFFvf9hPWY3OvSHjJcA-Bu2)KK~hanstA&_CqDC(Oc7R)<2R6Ti8BdHK1)jrQfKOQb@slD5Jz6xR9Zfh'
    '{7iKWbtn-mVuUD*t<o+V*I;Fzii|vwb1_~)Q2^eMS9fb(HLPS~uWzI0=gb(widkpWJ?RG_UbuYdVCH2~0`&F&2T)4`1QY-O00;m=Ynxr{2K7MVB>({N'
    'ivR#F0000<ZggdGaBO9GUrj|*Uq(eQb8=%Zb98TVWiL%{WMynaZ*FF3XH#@<a%C=RbJcxqZyec`-go_qOJU&d#<WVBO+Exo(*#Afq~0N$oMv<6iI$*>'
    '-9@sj>Z;zVYDzShfHwv<z%CZp*<B>qB#St9jNNhU*g%3TAR-A6j^}?cza;17zE^dV)M&;IKS*TNeL45sbIyIvx%ZxmC(|r1#km;eQCLReLLBAUMBM-3'
    'tSG~De1G{~tV$ealeL|mE)fI|!)g4GpWa^<rr;zSN6C7Y9>vEs73l4V-%exG!K{eZX64ClndOnH@lZd3a`zrS6kFZhKM;G{TOILudrO1~5IsH<qcG3o'
    's1SQ;T#7gqNYuk5{NdTMcojucQJzGii1O1Y7hxenXfw;>@=Ro@D8kbyxCi7ErAV`U5+?BvqwyZ}z9O14Xs;z!z9)9eJWh}4Z?U>68jV%}PbN+HFWZ|='
    'qkKIqqGpR}+?Y+1c!bPc&tPb2l$HgMn2HcehCo6o#_`cnl*0=eMiQMyNfC&CgcKHW0xuF6)k&5W5fB;Cz=C_x8)6g_n}@G~%3e{-VBkP&3T!Rff*CuQ'
    'B~d|?pWhR*!cjI$$51kjUW=`8iqxuC(>yy&q6xP1V&6P|9VV}^>9~Y<)EfUP{^U=fTq`)r@@_afp{`Y5Lc~W*%xZ9O5RKA7G|5h*G1jr3uBD@>fO(Z~'
    'TOyCjS)MLa3zDc1#=4?dk97mhPi)Oh!m{qy8vP5bzrPw3!1>|X6bM{d5sksx^Mg-@pEX*NSk)QL?20P^+$XYL_P~8Cu~aCY1=Cq^(tP>BIrewKa>;U7'
    'h-fk`&tB@<Fv$@$K~oW&ghdl8wZwP6!?P0{N2PqU1k`dzicm4POB^*wTnT*A-4~+y!MWGyg?K1FILB5mT863%ri;rKvTU0>=Q0=cFG>TmWONcIV~}2Y'
    'eL?@~mj(T~efWcDR0c3psF(J%7^!K#n5J!!!^8cSD?RvZ&b%S3mMr$A#JnZVnIfA+%_%lF4ZwiqW$`>NnOEsW=Vhy9_*vy9ln|4+C=?$_u7O+;0&h<v'
    'A&DTGUs}9j7O(`17eNr9itQpNWfv__stYg<ENdrc;~cERfE4(4x;vYWp$2O2xq$Yqg5tvH>*yp*kE7o+El%&E!_u_Dz@U~KG>FOmvLhScfKpRYkR%d4'
    'u(Ke&(fD8n%K$ud8>keiS5`S0u5^8HUa5T{{_mgtwNgt<E9L*Np6q6`d<5&jktlOmy3nxTf;O7vdIiBjwc+1Vgdo?^X`IapSV3@c8;gRtAIJtRt}1at'
    'n%cr9s>8gycvt<Gx^S*~YirrOU`>Ew4M=n%fs5XmfHky;3zYHh_lMp7hB(Z_baWyPqa!TzG)f~>8o@#jEC`b%dmW7fY-$MXKsH3_c$&p2*<M`!JIIcZ'
    'xP<F(l7(aO8i)rg3<eSg3<w8$Jch2uYES~o1Iywh5#eD0RTVnOnciLGY4=STVO8vO1u(@~I?`H9OeZqi)FYH>ODc9km_A;C(LA);VjNBB(Ic(!D2@E|'
    'd*Yw}ixy0Ep1r0j-8|3oW&``=0!ci9Ns8W#q6mk<BV#hrgz@Z4cH$ftL4#%oO<Geyo-s)l6E97I661H*;3Q6?@Hn!@Y8YTG*VNn=Oluy8iP7h0YnzYB'
    '(i>K;1}Lzr!Gw$y7UFSPI*$#?e%0Dg<=)HnI3LXtKw-$nJR%eZ%Ei26i9p_wz6M4eRm0(Uj14av?OaP<hi3&fRf4>Nm_aMB8pjCXm`Iof98w3MX<Wic'
    'Nj8aqNq7biN6Bm)nHIAYYLehmVG>LrpnydgbR`8^;U7m4QQlGc32y|B4FqwRC1?f1*C7at6i9mvYVD9st;i~?0cdUre18ONS8p90w3g@LSr8ZWe^VQU'
    'I;Mvyl9wxuSBi%$kb2Gx7yZmo@*3twS`yInmyW$wg#y6J$D}KdP#Qg&Tx+EkufVU2^7P2I-7a%igg^WX%Pb-_3wxynq}r?Lk7s6%d2w5tV_l?lDs%Fo'
    '_{c^lWN^_;cGvp?7YCRa5E!tNppkKwf+anJr6o*@7#?(hT5YY%%reY>SY+u2$b<m%k!Lf6oAhTfI*BGB8RF*=8QS6m=0AkK7&M?XkVA*d780?YjIm~0'
    '9L`FSC1db<dQbb?gYJfFi?PWO%TCB@c8C%|5}VI(vEp_|V37c$@!HS?T?T;yCo?{zH3LSMp`nD{CoN;mkq<k4L`J7!GK*|Kj~=*=-m<J07ZU9B$r7;*'
    'qq>i?EQ!MO?x;yMjce#8;!J}GPvb&*ppJpA#cU{u4s}eL4a%rFeykR4?9i7n?iChl>Cmo|G>A!5hG-K|c=mb^&`bqlBV*Vx9wUFjkC=q{D-anJ9bSMq'
    '5Fq|=cf0Sou*GZwr2$uUN9mI|O2!0+GZqd6Cl_tBBKj}ip;c90H1v|xXg3~%E3VcQ_|slq;7>$;@ZUyMjI2teERE+`{%Qn&M>&;113ck2cj(dfw6SlY'
    '8}2_iiW8{Oq`xc~lEVN4N^kb1I1yG<t0|AoFVeD|g-Q4-8j!3G^N2(P9Dn?k7lYEa2p)e*u0V{3u@q60eq}fqADyX|)T(b>h6IG7N37LQ#eKPho>l#8'
    'HXY;M*q{a?bT#O0puOiY`sI1?7qaBKe&&d2NyAQ!lOpM)Rax<ryJ<-SsEMUAO6j4Lp8S@DN4z#@VbJ3-20LXv-Yvs&R)`g62nbDj{oU?h*bp$%e)oAp'
    'bVOrod!zTH*WG9=yKQW1VV6T!4`5EtFTBDV@zIgi6Tj2FosG3&x1rat)f)9`x}CIDr+pU07Et<P-}h^ky<}77`j$l$;SlD^N`@*icW4rVN;9k{$0cgj'
    '#hd<1Tie}^-A3Vo+YmmOUm5M^MwCSCbo;#C=x%m_*U${{sySyaaOqd80ujVufX0hvfS)Z(+wJuVC3z6=%iInS@+c)h%xi>IgLpY{?1z%O2hFxkXtKlI'
    'v<1n0hZ)QY(3Zkvn@}q5Vs`Wb_WB?9x1aYLZH<*slvD%uV%R}17Sz~MA<&OOcWe7oP!CfBx<RAXah(97b)Q5?s2~7TXY|kz7fz2|0ODa9BF4ckqy#hY'
    'A7%MC03S3Q%Z2P&On%cyA#Ox|2+sj=073_D;j{z|sT9HzeKIYE^W+rYBP0(vE)P}o2z7zHFa%gh2BiT;Mc}QYlL>UiDdD3$LRbfXqqPgTogv2NF?5|P'
    'dLL%_6naE-G>*~5E|vi=i*Y9U+e2syC($^+&?a#qaGk#w9O<JF96Ets)Xp%TRaT1>p??a}!1KCjoth36P$92v$@bb>sA_;9XOR>5iLF(GYVw-Fex|Y0'
    '#;T*xYaOQ`XN!r7NrP<NfJd!LzZ6p9vety^;$CS_mn<D(PD&MWDSvq)CF_9<*uJdSt9d$9r#-fmYaQC&+z^Ak&92z$?e6yaPsNh~P_Vu?7<BtXF&uQe'
    'jkc{=6!w{~FFP`hq~w<-oI@gvx}}_|I26gN*dd8~z)q`@yW%9CDj*N~G|fp7XB23)vAb3;sXqhbKolI80mlN|3xs9_>=7U0p2;N2k1+xgQ&i+M(m}BT'
    'oE2_sRzLwzp=^py0l7V7L1bhEV@Po>3<xGK`&A14wW;eQ8@)oU%(B1^aN(#s6!c|ug5fl#8fH%Z)>d-Zw!qVcjq(m>(Cw2rjf<0=@QmVAfb<HOS!j|r'
    '%=(#!?#@Acz%9!M?1?$i<2H?qer5En-lC-OltV3!E28O#xrcIP^rmdfS><ZGX*dOz!_&Cfgy+-`{2Ko7O#g}H$;}rRKr@l7R<tG4E-Hdq;PvC63}NER'
    'EgT_3V_is%S{a>69IT&#eJ)|bK#0((WRy%Ai!C>_AQ35b!>S3cZRhcEjH0n+_Ao^u%d5=+TsLTrm{{2r`(KhTI9_Q^$(byg4%=G1Q6a$rnJmr6xdW!a'
    'ANgNqJyMj&Fe!_Wbl5Bwu*d)<F<}ga*1T=NcnlBfU#Z~m<7_fOWmGUwV{=a!-OU7NL(hP4Cz$BO4{06f&nDo&b1??w#%3?^%OEax!=tDNQx3~%6HGR;'
    '5^8^!B0BbVgc-cG$%V$$Zk0G-Hs)H)601Tywu*a9;W@=ggMmxp;V;{npf$y&%5Q>J7AZJrWV>=Lej)92gBq)PxwZrBdAysryR1E5)sE-uI^Hlkx>RmI'
    'n1C3(!tuO##gqEt6}hSDEJ?s+v~~bk;l1IgP*+8k*R9P98ImG*Rc)FEj*DoAcUGkHaC;nMZ>u>F#u5p$7yBL|jiH)1qmg#Wf3@o(|2&G{L}SK15<a-S'
    'Ki>ZS0WR&P|G0P#OU5Y7$LMCFkI7V9ElJp<`jFs+CE9E>V{8g0lbt@-Uht~AtCkYAUF5ATT#Gyyv!<-duvyD*B(MrWgVtZxHiF!~D_~_`an6Mx-H3Oh'
    'W-Gwg_FfbF``K|1K$6rxYoS5+8Ej{;2?aJJPn5LsI6C!9AI~KjRQ0T*r;%Fgh<W{Ztgk8N_*o|GQCrr$Ru!a2U0d4mwp9h`HrG~=@3;bsL%YsKwUwO)'
    'F3oa@78OHEBHjlZLi|9+jyt|Qr~+0%xr3*XObd=8wQY&%I3nlnMj2O7Zb3di>ySjP2HnZ@pdU`idofR7!oUL~Up6J!*D!IAWgS9a1I&@m&__g~@)(9C'
    'z;=Mw1u%IO6%_aE?F^qCz`P#tj2(P3i)OG?uk$#h6Nn*cY;lr-sIzquv@Z|fEknCVejYy(>uY`V>i|0^;bD{{07S>p5pE}8bi3bu?nPF?q>b|U5LO5z'
    'mUk&-_{{R^YGSGh$DeCLISatSD4V4vn+GKp=&3wv<B_p#7zO<<!P6Rf6YzxXh9BIk!wu<;r~%1#_vZZNJarfIl)I|n3b}NEhf-!J%UF5)b-I(I+W^bb'
    'C`^*3y$3@Ln_~yah`=yGe7GV$k^wb7X5$r=46@3}-6uD~NZ4<?zxkQ?KmR12^>&BbgU^KW7yW>pvofZ)@$a2wk$CC))#)6^89hP_Pq{1BlD%Fc?$_(('
    'io0HVyl@1>=A2xVw9kbUws|(&O8Bbo6wChZSvtDCOEuAT<~c$OoGuOvEpWVCr|aEZDnp^;Qklnr9^2jADeN7d0ste|M}#T3_DMW?MHp@Ov;MkrGC*$7'
    '33@jN>sEf1>hat3tYF}L>LZc;0Q--^7)<RvvJ6m~=N(CDJlkQ<r^a+1p7l0-dwUn3>b*Eh_$v}ZT3>Nd=ndLd?fdY6$dJx6%a*6~t}c%7d>mmrIl}XD'
    'gmQCKBkb+Ceva@R9pQO8dJm5`<fO-AHs{`_*W<c7LLQMQV3P3Q7Ao?MF3{IIWw|7$QJtgw8jg>9?9X<4(%%oKM-G*|p0s88Iu?s%4Dk+54(-uY92n*D'
    '+`-e4A=JHhaCmO-!+aAk{#!-w7MENQUwLseme(GpwI1=!gB5ubqS*xd))v5jK7Vn}VdRzD{BY5a0<p0+Todct{oz`#-yQ7UtqGVY+^|<0Y0he(9$Grz'
    'k$#>hx$3cAKs&Ik0TPwZ%*sgx#XVux%MQ#)`yM<o-eQMrV4I(D#ML~ilRfj+Koq~m7Go3cPM|-vml8PTrn=*}EG(*FUb+@RP3ge4g%eDMIl~3&+##O+'
    'suTuks|=?~t~iOuQSUg-$hjeEz<$sq0My7GlIC>J?RZ^LBYG<3UeM0k`p3Qg(*{k5qcp%H)(mlv#c6lAHtdQ|_O9Rlv@bTV{$329ef4YcY47^-&%i>7'
    'y&kd*xk+O!Hshk?eI;adWk~dx8y;T$W&fGzfBCQaPsP^t<-hBR=BHPGDmJe#|4pye5$o4)znF*=JY11{^_!VEj;}9&4esyNPf~Gseff8ER9AfY`PI)v'
    'di6yrUY*3Eyng#L{P*&|h>gdJu64^oC?4V1j+5*#On|Rz3HV+(c_10`cS-96Jnrxq7<T_Yn+(1c!+v+cN<!VF<HPKY?16#CIUtmd09l9vun>3_7x%en'
    '=WF-l-cEy%J4haGUqPK}@e&|ralm4PGdAcx>3zSUpYuF+KiON`gogxGaq`5)KG`8jSX8cC)852dmh9LfQIa*S8Ue>lRO~^mHJHzKNA;z211Z~%)kd(O'
    'Npxfrp~f8T#Ynqsu*{B+ljxZ(dPZRiHny&0E){|GH#9@-gd?==0ML)4r%F^@-Mgy<nGx?g5<@7Xuo`v+iUT_K;1o<jZUOL+o~9n36WvhTtl;U{7du{X'
    '#eMrEkn}dv@Gv2yvZN|o$cRhgSxg0$(32yC^nj0k(NWVpCTZtw)yb@!(J9dA%_x}_7yzJFw8y<*Qhk{t@MI69E!0ptHWE~%qxWmrCCAow!J!(l0)2Ye'
    'Rp2LMEf)&k;hZprP@QZNI@dD;LLa47@q1qbuDn(6+TyiG5YWMtqj=xDGu-%tKy0n`*PeC<9r2_)Tz@8p*O$KlJ1d@TU%&ky>!Lf@xm%-jqMgUToj=A~'
    'A@Zh!;#@Xm8FB)N8c%bebj2Kj;?e=X;EP*`$XkI~Bh}d&R5A;(FyFsn<5z=*Tqslp2@4QU4S=YkorPFOA2llTGp#vEREqK8fVXg=RTVU}%NVDT_(5g)'
    'khyy^H&6iR@mW7phH6<iVqK_&CSbPoAAx=R8(v69^i_0LG;0gBtaJMIL3^RcqN|zy)fK1<F~WU*0D3KNh#*%%k{vhiGmIOZeD#}9jIRD0a3ceYu<^Jp'
    'UR`~WiOKclzmLTUK@$cj1VKO{Ks)bScdqW4wo43N+q~n8&d4(q6S_p<a%`mT<vym{!(5$iQSb@dWz{@g@xgKX<AK`pG$_5cIk@Z<bi(*lD{x{2ylM!q'
    'mb`%CZs(bnE=(`D*FnR^Gii8FfCGPEgiqoq5A)H<nP~FW6*RtSL{|jxnu~jZ3u6&>qw>5s7=%-Os|&1xHt~EBr{*%2iV^C@7GIm-X>jjLDCANzlPLyu'
    'JZ6Q{X>zt}^I6_-GnS5j=;@q$l-AJu*KhyV9w77|iLI+2D@45xU>#h<tG^M$!8QPGa2B8R;J@GgV@o{vo><!(Za;X^+uRi3B7b`Iqiq2ov%3MHe*o@*'
    '(*y5#SQGrhjmhn|Jd%W1RN9K$n4dhugJTVFIr<xGgAI01+@I>H%$h>Z>h5;jMpk|I!Gi}hc7bEBR0rtw$?!Ai;Za@VXymjX;lH%OhH-e@AAezPG`u2~'
    'p3t9_dGM|Pd6HCfi&8gb{blvyH^9=}@{IyVW4m<tb4B=T>#BX)ib8B`zyMZNi%LIPbevVj?TBt8SY3k6QEU6EcX2`MqgCF$x=`N{x3>|MVVs}_N>H&{'
    '-Qkp!1pY4Pyq2-tlPurs>CHuG)oKH(G0lEOd3_u4w|kSjshey&n&mC2+=r`-=B%SS*o&uy2W!uzZ!wwCT}@bo@E9VWWn#OT<)WD7r?_Lrhra@=S!u^c'
    'i0*e%`;5LEs6LM92%){4tI-BB5N9IG)3j>k$Oh^D%+9NCN&Hsr+sJkA+O>zh=WC&(M#ioau5|gM{cE*`swd=6=rD{`$?<r(mKVq5#aqQnSN+!w*JydD'
    ')(DYRM#EgGM%F7YT4!EZVAWRARp4^24iif;(C1X?@V{IBLYQ!!`mv#{)<}1bCko|CU%`FJYk8%Arx0)Kc3cw>@KbxLYv}WUc9n#B-0qHmBRD*lr4<9`'
    '9}@|8XWKn*!#_@Ryn^hk12=L+?TUy>KgCxKyPy~O(naM}PP=HuExKt4H7=8dtE_@`L1y){C>X>3osPx4+{A$5)&J~>FaPT5XJUGCefjf|fPeoc7NhI8'
    'Kc9({t6!!kV)WZDWH1rPJ`9T}cxjn|3j^uA!xwC*)LK<{vY4T+y;;pkN5nd(NumS{_TGt15|Ny#UGkYuBVuhCo6c{$IJ>s9LMk474v&s#W5*%a+%bvX'
    '#6?-?9mXR*B1}8|&iQ4@DQ~s2gOGF_;aF``+ogQJ;-apAi=x|V+lDr7ofHV_=Qg;S{Nd;*oF(P1-aWLSr+hcaD5Z#vT;-cBzQ^lA1pKKiY!)MMe)Qr{'
    'gRAG~Hh6+J1EEG8(R#yk*(Y0ebpR#c<%JJfbz-4K2^FkPRkLfmyPq9wu08H<nl3GZ+zEn)KEepx_TF%3Z+Nh^*6Z`tM)>8R*N12CLfT;a**tcrv@XjY'
    '!1nskJ^1spwYL7O*PlN_mEk>_Lx>cn%B*N%dXH0LwOK>Sx6kW)&Yzfp?dorP;H!T1>+8$^0RHOm`t47)r8E0%`|3x1F{FQQ^j)#$e;(p4(oe;w*KdD0'
    '6vMB6?dseO-f7iwWB1hJ=tBS0W5YM+rY<rCs8Ju09xd=?EmQU0Tw1rx#SOO4b7-|W_frQrI%V=u$WH2=TeB|eR_FM)^Ib3HUe58mIH2sKXdim3$BQvn'
    '%^u_84Yeu~t>UCAI$E?-bz!km9@Vaik*Wx3L{Q;ApD0wP+b}HIxeth6H&h9_%YH2fBU%k4739Z!d~)^Qp{Wvp*^k95_#;+OZFKchN^oP{m!-oO?YnPl'
    '{Ifu8uKml;#OC(e2FDl8E;QI3vLO^RYu&BsM8^7`g~_4b*f@bdcH|tPWDlYv@6=Q^!v>adk3iWQN&cn+?+1AYK3|xA_tjP@ZUa@r|0?{lC@gIn^Fq_K'
    'pQAIE<T5z@;?ce;X2qxNvfufRa5LOkF9R#@j~~oFw>7D9bhe^1^Wh}`UMFO2HS5K!2N75x+`t4NuF?&K>6wa8J1MbLfLbB;>Fh88XdIJB<8jd0p}K?3'
    'KZ_&IbxiSYW!@Bkc1InK$-#O8_!m>8;n_v#ETq_;6^X9T48s?2J-BS0r<a$kso3I-UPdOC)I4BF#>Z6lJKW3mXV+VjRz<T?gsRfj{%V}LF0AY<&lpv4'
    ';=(2j465Yy-npR<W=lPS!WCPmqjd4FM-m=~m`jqgFj~LQopm`^HDP0WU7cUOR%t7n9&uX0qO)#tU(MO`pi2hme8uRxEyI7`mHry<^ud!4KlEipA&KHe'
    'yl)8|veq(M6|k<WSSh*cMzieIlgAg(p57*4?{)!3&*eq6j5hm~F6<6ewjf+h9sE;c<k&Xi`Ejsvj=kJBReiE_y*uC~Q>m>rw}O{Ecx2ak*RT|hi$fpI'
    'i?$Q^l_9JBcR@LT3;u1)3HA`U)F7O>c;=;pXZWZZ#&1R^nfTz`2<QbynG~wQcnXDm&aF<q#^Nt`{>|$DuDEIa>QC3jv#TF%!Eb-v2fXz5Cq41BcYXO^'
    'MgQsEXIFpT7mw-4;QDX>@otTi>a8Wot~s_)Xar>$iYjgy^XB%vvk1^8pHXajQ&u^?Xg1YxCd6%p;|bm8z$<#3tdZdW5mMAhO3kUs8aO+qggq8BykjzR'
    'I8w_5Zi~9~PZuCbe0@otN3N2`uLJM7Mh2XxY=X5X>Xs0l<X3bWnY)>loTf<Lka2j&G0Mni6VN}P6<41g!Ugzua_|Z}HYcrwJbQp~fRyx9Q>XyJ{L_0n'
    '1I3EYoHcT?F5iUHoJ}+*2bsA{qYlNdSaYR1=Ib<Giet`itY?Ii^ZLj^Niw}H+||ZO#xP6cKb}Q$QBoU-x_>EF>cUk^a^agiIyh%q)oiKd$4zKFKc6^{'
    '&rSx4aZY{;&XLdu0BVmFKCuy>k(@IBort!BKY<8a%$eTD07%O-i_||Z&weMQDr5}(+f<@Hl2^4>6lYKKY&NxMon&KqN!YTg70W2+f6*X}QL~4laSKvS'
    'w$vGye(ev?FKPzK1RKYqat#)}3ALf^Iuj<oE5VPQsj%7(-ossT6W1=zcWX>L12Q`xq8YAph1#YZY}aI#knE%GtMkzZAqEF3=Rg-FD)L?aTf6({d5{TO'
    '$NgY(LGD>C5W{7@%&Px#)4mcmj!(Bj@-ficaKXDeUOAx)@lIU0@<9+)$6}H0nl4b+`snBKHiCT%ftZC=Y)_+7GcJg1K2j-b29#qRH%KZW0ll>~4(tmJ'
    'e8X>RZFn&JY^N)wi%M~BTueM@{!};LT63HoLmd>Cr#)5GVw%Kdv(av}=nCd35_nqsbrlU^xJ=7!-}yt5fxYp4;8Q$_?2o)UcD+9Iw}%IOccbc#&gIz('
    '=Z4%_8w|I)eca}gba0g1WR#U*7Gg3`=KHOSJ9xf5_;?+f?+*M9%w5;7)q%Xpq8ndALASrAaVoQA+CSb#5qI#y+=^-J?mbbz(f&_kKaiQviz*>CM}`(m'
    'mb_rMYe*)Fb@O%fE@*DSyx)awx8d3iO-i1*O~TUn?hP{Qod)Smt&m*!b3Av$aZY#ry{*S2rd3w5IiN2eeM+|kC_`~CEpb?F@zJAqnK3ykQU<fFt2((u'
    'gKLksKke2w_`SK!-I+Vuy4LZ>?zs|&teGu;u5RkwF;jQYwK`T?hV4C3=h(QfNu6aCZ%N(!MeM?n$_smaSKC9p`tofFwfxSz{2)A-QH@k$n~Vgc0^`-h'
    'mI=0d+v3&@dUI@{HZJMVt|Fk4l9mOnKKyXGQq0;2RzPdck!Bq&k)7${b>60Z=TU8<%5mOwt<do~4e`qwvXXUiIvr-}a^Ia0>w8G(V&UDdk=bO<mtp)g'
    'CV_a4aVGkT6+DgPhLzs@3Y@&UCR0k~8y@tbI?RG%vQOgojC2+K?IHz3<%j9)@6`DjO)S1T48gK<vuM1;W6^s+jdco|!%&?+N<TQ4wSSPsX|wT1X`|&4'
    'mTS*q62@sSoz6<Ri4T-2OIvWP&#4z3<7Y7PXgmmC`zc!_{Jh;MF`^)l*GIjhXSvFe2V`vlea>s|6r(O%pJf8Y>HdA?yU~9SAL0=l-aGGz;mOr6@S7ar'
    'L=@MTpSx!_zWf}6;D_<`+y7m{A9&0A`tm<wRQw<Cy3f^5GBLWo{D%-D<QA9898?rk?Y77KZgRzL@lgx@Q7#!Beq6C7%eRrPJzL_Era`YoWHKlv2@E;K'
    'luoB|8pyJ-P6&ouUzFHHmZ(W>BHvW+xH_9hM&`U;tWZKr%8HSA4janBS&N!?m~PQm_#B0xqyAnFAa|{Ei(@{a+DvY?Xxj>D<*%1i`(G@Z_n9}!LU(|-'
    '_f3K%?}EVXMsFW{Y}IM1B<!}_tPz8o4wr%gzxeX6u6~Ti=6<;&`p@v-+<r$qrH|{dI?t{z|86A8t6!xj<_`F&RM?-7gfcv=;qdR<FV4gpsP#Dr*aQ#p'
    'l=)Y`xxV~+_;V-E#xsH+mB}&o%R7i?&ye#%1^gs4_)oG@kM6q%=Is-0RsDb(mBZ!L6K=Ae`<QK_4Tx+pm=ARLBMg=EqB_FnAoL~k4Kqwm!*ndle}_NH'
    'aNglSoxUGyK$g>zx7a>%U{>W0fJ$PZFw;Fg?a8-0bP724qfv)v)37L@T6eww5CoR8sEZ_2_fwTUjtg$heA^%s;b|6+&Btyh@f$R7phq)?c_KoDXTBSy'
    '(##hlz>oAL1M;oq{jY4ow^8KIo1fpW{>*(1gzCNlu!M)|X}+AJ{1cZI4scqk<k@qw^T`0KeHQSB^nCLY^o2Dy6DaHb)9z3_<U?}u3aKQ%LNALAZ$C0&'
    '{yl$1O<QL~^nkWu<^sg%7qGa+ugoo?Iarn?ZVXa__ZFsPiX!@~m~(4EqJF<kDaQi8J1~k8PfqMCA^t^uxxK>|C2lKUBRi2-T~NCo5X%aI4~*sGuLqFh'
    'lpyl0VDVJv$gEGEsVFtMGhJ}(d}Ywv)vn>B5i!}Zt4#a>!eT}#b*m#(1?<D9zNM168yk+*tC?y?h`3?nHWL5yNq3a?GagTmj;qbz;+OjmxFb|`^_F<2'
    'XwGL5{Fe(pj-a}gA0VOuQtetdnWFXlzV6~1zUH@%D{3k@$uny#lT43keO^%79?3pR5Ri$OSm)Ux=2s-IELT_{uOZ)F)?}CNbm{FZH3TnBIDPWS&J147'
    't2dv0dM|NKj&PGD+;mg>wIw(IH@&E){I-*RQxP}Mx0T_W-d2-(o9)D}t8xA8K`b*`^Q^PVsrhAt?BzylF4i};6j+=Fev_Kjnp^8?PoVF>uBtnxtIk&%'
    '@be5#re(tUH-ATG(K;>f+3{`cjyN&jm9jphBl9lFkB#$3EWPBQf%>A!Sbh;~tj}^5l+#JxA=Mw-txM1As@eZvYmoCj9JBs7=b~=E`~X{7sI)P7Un`IN'
    '=nBr8{8Fa3_PmQGpbfw2I9VO0MT%|#ul5S>V=(|8@d%rZ^p#p8JC~(<&4uCuU|B&4Tl64R==Ampu$`!?Cw$*-EY-^rJuk3I*Jo$w`0zRqh#jb2&^NcU'
    '<TTQkYv_!ezE^-O^Vsxz7##)o3_N$yTt~-e5>9!Al35+o<JsBOFMv@{#2yAFljY9>cq!`e!*`>yhwtYk&bdwGZ%K7fO=UChjXID))Gyq+aA>@F|AIk*'
    'UB%zSuotGfbj_kJPu9%I)(mfKE|?Ic7t(}sI*zF_@!vTCzjI&5x`ly_d)a@y%+2`oZDeo8AN|=HIp0Lx>Z<*bJ(-!?1V;4qIY@{8p@Tzr_^!<@lRh)g'
    'EuOy1XK!>2Y9zmJoQ8?{c7X;QcmBkR3d4PKS(?FkY+k?p`I#ueO7Mq!PO|H_|1=U4O#gav_0v?G#`uo662AQW%O9gtaB}_jS5tsU*O&hqbF#htPqA#!'
    '{b<YFbl8=Tx!h24USeoVKt^_6ImP{x>&u@_MFM03%%5Gq{en{5{)ITczWh~;*C_3|l5<&$MR;7~(&6XSH5RF<e;d@GHjFRs(dj_-5g2)2xGul-^8W)+'
    'O928D0~7!N00;m=Ynxqp#V?xb9smHkegFV900000000000001h0RR9107-6iWpZ$AWq4mrMN?lwMK57+a4%tSX)ks$FJ*3IaBpdDbaO9lZ)9a`V{dL|'
    'X=igTaCuNm0Rj{Q6aWAK2mnHBn_XXbSY1y7007Vj001fg0000000000004jiJs$u7Np5sya&T;AcwbFLQ(s0!FLQEZFJW+LFKusRWo%<_Zf0p`L2zj<'
    'YI9Ia0Rj{Q6aWAK2mnHBn_b^}0@m9#000!w001Ze0000000000004ji)FA)>Np5sya&T;AcwbFLQ(s0!FLQEZFK}UJWpgh=Z*4<wZf0p`E^2dlP)h*<'
    '6ay3h000O8LTj5{><0Bf;w1n8@rwWeE&u=k0000000000fC2Sa002pDbY*gIY-M;~O+`~*Mnx}ka$_%ZbZ>HHFHLV`Wo$!lZf0p`Q*>`~WiD!SP)h{{'
    '000001ONm8Z2<rPBYpq?000'
)


def sha(path:Path)->str|None:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


def find_root():
    for p in (Path.cwd(),*Path.cwd().parents):
        if (p/'Interplex_MES_FE').is_dir() and (p/'Interplex_MES_BE').is_dir():
            return p,p/'Interplex_MES_FE'
        if p.name in ('Interplex_MES_FE','Interplex_MES_BE'):
            base=p.parent
            if (base/'Interplex_MES_FE').is_dir() and (base/'Interplex_MES_BE').is_dir():
                return base,base/'Interplex_MES_FE'
    raise RuntimeError('Run from Interplex_MES_BE or the parent of FE and BE repositories')


def status(root):
    found={}
    for relative,wanted in TARGETS.items():
        path=root/relative;got=sha(path)
        if got==wanted:state='ALREADY_UPDATED'
        elif got==BASELINES[relative]:state='V03_BASELINE_MATCH'
        else:state='SOURCE_DRIFT_OR_MISSING'
        print(f'  [{state:24}] {relative}')
        found[relative]=state
    print('[SUMMARY]',dict(Counter(found.values())))
    return found


def data():
    package=base64.b85decode(''.join(PAYLOAD_B85))
    result={}
    with zipfile.ZipFile(io.BytesIO(package)) as z:
        if set(z.namelist())!=set(TARGETS):raise RuntimeError('Unexpected packaged files')
        for rel in TARGETS:
            b=z.read(rel)
            if hashlib.sha256(b).hexdigest()!=TARGETS[rel]:raise RuntimeError('Embedded payload corrupted: '+rel)
            result[rel]=b
    return result


def atomic_write(path:Path,data:bytes):
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix='.ipth-ecn-v04-',dir=str(path.parent))
    try:
        with os.fdopen(fd,'wb') as f:
            f.write(data);f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    group=cli.add_mutually_exclusive_group(required=True)
    group.add_argument('--scan',action='store_true')
    group.add_argument('--apply',action='store_true')
    group.add_argument('--verify',action='store_true')
    cli.add_argument('--accept-reviewed-candidate',action='store_true')
    args=cli.parse_args()
    try:
        root,fe=find_root()
        print('[MES ECN REVIEW UPDATER]',VERSION)
        state=status(root)
        if args.scan:return 0 if not any(v=='SOURCE_DRIFT_OR_MISSING' for v in state.values()) else 2
        if args.verify:
            passed=all(v=='ALREADY_UPDATED' for v in state.values())
            print('[VERIFY]', 'PASS' if passed else 'FAIL')
            return 0 if passed else 3
        if not args.accept_reviewed_candidate:
            raise RuntimeError('Staging only. Review SOURCE_PATCH_REVIEW_v0_4.diff and pass --accept-reviewed-candidate.')
        if any(v=='SOURCE_DRIFT_OR_MISSING' for v in state.values()):
            raise RuntimeError('Source drift; do not apply. Re-collect current sources.')
        if all(v=='ALREADY_UPDATED' for v in state.values()):
            print('[NOOP] Already up to date');return 0
        payload=data()
        changing=[p for p,v in state.items() if v!='ALREADY_UPDATED']
        backups=fe/'.ipth_updater_backups'/('BOMChangeReview_v04_'+datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f'))
        backups.mkdir(parents=True,exist_ok=False)
        for p in changing:
            src=root/p;dst=backups/p;dst.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(src,dst)
        (backups/'manifest.json').write_text(json.dumps({'version':VERSION,'files':changing,'baselines':BASELINES,'targets':TARGETS},indent=2))
        applied=[]
        try:
            for p in changing:
                atomic_write(root/p,payload[p]);applied.append(p)
            if any(v!='ALREADY_UPDATED' for v in status(root).values()):
                raise RuntimeError('Verification failed after write')
        except Exception:
            for p in reversed(applied): atomic_write(root/p,(backups/p).read_bytes())
            print('[ROLLBACK] Restored original files from backup')
            raise
        print('[APPLIED]',len(changing),'files. Backup:',backups)
        print('[NOTE] Python unit and source-level checks only; test SQL Server + UI in staging.')
        return 0
    except Exception as e:
        print('[ERROR]',e,file=sys.stderr)
        return 4

if __name__=='__main__':
    raise SystemExit(main())
