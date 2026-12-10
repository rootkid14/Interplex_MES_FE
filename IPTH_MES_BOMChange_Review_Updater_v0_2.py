#!/usr/bin/env python3
"""IPTH MES BOM Change Review UPDATER v0.2 (candidate, source only).

Copy this single file to sibling Interplex_MES_FE. Run from Interplex_MES_BE:
    python ../Interplex_MES_FE/IPTH_MES_BOMChange_Review_Updater_v0_2.py --scan
    python ../Interplex_MES_FE/IPTH_MES_BOMChange_Review_Updater_v0_2.py --apply --accept-reviewed-candidate
    python ../Interplex_MES_FE/IPTH_MES_BOMChange_Review_Updater_v0_2.py --verify

NO DB CONNECTIONS. NO DDL. NO AUTORUN. Run on a STAGING environment first.
Fails closed when source hashes do not match reviewed snapshot.
"""
from __future__ import annotations
import argparse
import base64
from datetime import datetime, timezone
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import zipfile

VERSION = "0.2.0-REBASED-STAGING"
BASELINES = {'Interplex_MES_BE/app/api/v1/endpoints/dashboardstreaming.py': 'cf910fedc29edf8f1a424a65da058d1b5ec0b06394bc73b195431eb30ef83c37', 'Interplex_MES_BE/app/api/v1/endpoints/modelconfigs.py': '552251f87651ea6142f9fed82adee65e3357cd0b5e9d00cb68b6e3d1b0cb8dec', 'Interplex_MES_BE/app/services/ecn_workflow.py': None, 'Interplex_MES_FE/src/api/modelconfigApi.js': 'a37b62c058e613d616c9a65c3577a125f4f61a404678c447431cc39a50faa945', 'Interplex_MES_FE/src/components/dashboard/ECNCard.jsx': 'a683d3d35095785bba3fb57cedc801e7bb02163d611052ce6b96076a48f36c05', 'Interplex_MES_FE/src/pages/BomConfig.jsx': '7be37f4b193fcbae8f4ba4926a9050b49f620c19e5f5ec2ba5e2e5d0dd1b46ac', 'Interplex_MES_FE/src/store/ModelConfigStore.js': 'd8976fe0d3bda2e724a9852aa912097a6ae4fe62cf3350ca8d292a59112246b3'}
TARGETS = {'Interplex_MES_BE/app/api/v1/endpoints/dashboardstreaming.py': 'afe29e6aadcd9c1e7027fbec2e64b79c297bc01c55dec1be57563984b9a0e6b5', 'Interplex_MES_BE/app/api/v1/endpoints/modelconfigs.py': 'b3c92aafc5fd9bffb825630be5528517c9517df07f7384585f169373d5e375e4', 'Interplex_MES_BE/app/services/ecn_workflow.py': 'e3de31c0793c7960cac3388bae68c0afe1b76994ff9d2ab1d4653050443fbbde', 'Interplex_MES_FE/src/api/modelconfigApi.js': '9c6d6180a4fb0a8ec11385859f11ed23a40c1ab54080ad4d54263f5c80375384', 'Interplex_MES_FE/src/components/dashboard/ECNCard.jsx': 'a9dfc905eb6a7622731eda7505abf5c693b0ce6c3ccbb492d4243e0682ff7060', 'Interplex_MES_FE/src/pages/BomConfig.jsx': 'cc82f229b794e856979ea4954f8981fea4338cc290fe2d13e4e01e35307ca273', 'Interplex_MES_FE/src/store/ModelConfigStore.js': 'b37ea6bf0391a73c1177bffacccf0db771f47b75de80be951f61c0f3a5a81d1d'}
PAYLOAD_B85 = (
    'P)h>@6aWAK2mrK1ie23A)>VEK008Aw0027x002pDbY*gIY-M;~O+`~*LPalOaBweSaA_}gF)w9qWN>e3Zgg`mWMOk?VsBw`WOH<K'
    'Wnpb;Zf7oVdF?z~ZyH&e@BE50L=lC8D^7azLWb2~ATbjRZout{JO~xV!PK~@qN@r!$g;Gpc^;`}TdUPRjFfElHqx}V_ad!iYj+>$'
    'o&Ui<+3!2&)cs;`ob-&;Ja8$_`OZ1t{Z^&T=BDKk#a<e!X67{h^H;WM<R+FmBNN4Tl(|O4AJxNV*IYQ%Dv>VzazSmUMCx=-jj_$g'
    '+h6L6u1@J}=}vLz8yGawjPYEtlvxO@Y*Bk|8aB1v(LKka%1kp(yW$@{UYXD3@koY&wq_dMVE(gZs*0ZD1Lw=JVmO-W4%t&|dSH&J'
    '?!%ekPg~aMsiH3B8SI2w#~s}~b?4Og4#dTldFs!z@mPwTG~?K`&N|kZTJc?nSF0=bbYv>l_yD%9oYMG`;*a>UX;Z~dcjXeP=~S`2'
    'tBgod+Q_Cgiy)B?ahCG{E#On9ZDj_a6*ageYMpB;wPmUr!wWe3L^m(oS;}NWRfmp;V@(CZH;r>e*TxOi=sAj$aIRzX3ml+0unG4N'
    'J~t@F7>?|rHD@vIBNd+$rD85OrW0~Xo#A*S70WpSuki@R1o;Do;dRGa@&Wi-YE&P?P<COW8H%n4{sn$hb<?J}zyng*_yvQX$mH{*'
    '_4VJkNo(~xQfoCE?LMh>+U-WI-|Vz|+rd*!!{8{rFo&wHQNyv}bT)OQBHwCY$cz&{HZCv(sh06Ke4A*e(GgqY;HgY%tFLOLb+o?u'
    '>-J01?;gD-U#zeHp$*(lYWwT!x35Y2<@)-c4oL0){$)GxOkWX3cHJB)I$~yS>N>Imr{Kj@(<$j&3+hu;n-IfvND@B%LHJTG6wOnL'
    'vaM4(mp&_oh5!&pGZr+!F3B7h<2ts0>S*T_)<^sTqk)uKODUvyit<F$k-tM%Wt5_YEo;V5I@v9eCxc>92ELWTy8~5gv-2VRlbCwq'
    'T4{LB1&>M>W>H)kFJ^OKhly#C3zKL@V5fu73J=IZqxY0_k4f+7;Go)lT_&bM$w+ZPuEzwl_?SV_VKy1Nx{IjrW)sOUN&C^0q8tJF'
    'LecbvMTui_0OlOEf}-OxGwLX?S%u6NwnN&TKCvBh4g|GkFyOdDdc6i&%<(*S7%q_A$48hBiNtYVz#ZC{Ay6|M=~w3Hq;T9R3^;b+'
    'C!)s(JV=CLFJ?2v(kOztyh<FxXg{<rU<BGqsZb~+j>A{4(E=4hEcv)og7@z6un!treC4cxKWZjwZs73Gon<K%n0VDX)mEcdYe+yy'
    'Nt2t#eBr>nVu|b)Nwr7Z3mX7BYWD%c9`Zo5?oVbHYUaXlQbD}vb`C%gOc}Up*rjMxer}FzVx`V#HD2_|&pXX_WExu$Y#8aZiH2xt'
    ')&a8?|CS2vc)!tYFuW3gSmvZp9sRP~IXWbJueTyZA~Ya&QTCi8Tk^h21-^$uiO@H5FoWO|RZyK3i-~|9kXN9kNbmC&C?V?{Y$O9i'
    '(ORmAdNP9dF^J}c=1hsMSl~j0g)<^H?hCmcyfrY#!0(n~oKguCk4_DV?+_T}+3s$!oQf?3V4;IxpsJ&9s0wyla@oE_F5RP+g~*+-'
    '<;r}~M+kjz1quqh20(%>Wh@mEIVQHSun^k;vVnP#dd8SUr!T{V)mujf*Fy@ch+^tgP)0CYvzaAogUZZ441komQj;!klRr`rYzT<7'
    ';MDG~L209zoNN8L;`fHLT`d9g8QKAccWFQXy}QND00l)R04#KQD}WId6y0FppN+s?#c505sC4d-2K&JHL;=NhF{GAdTICdJ?N8BI'
    'f~yM}N7uljS>O$8hE0@nFoMbmoELgd4e(>&4a^^RmyvN6hBqWxVCNPda8ft{(1*+^8ZgTWvag#8DiQ|JW#2NnbT@ldDBg#7FgZXD'
    'VoNL=2)cmchx#itOL(jB*Cda|9rl8;r;KihE%|E|uYPI#(#Yqco8sQv5Om3c;_eWWQj&j{pfk9W7la@KJ4j+nJ|dE+8<ARp@qBB2'
    '^S2uD&<>}eS9u>&EX0U}8MnBfaj(~P_V3{OM&g7|?Ei|@Q@mdhyk<DIGy9Y|W|81G>etQ^+}auPiM#$F0(^-AlFf~{^c~qTg7eLJ'
    'Qf%x4c+yQ8d>qEyGBo^5CiQCL035VNtxa~wFV;7IV3D%a-*1q^Zl~7h^*Y_+U1LHFaOak(!kJBLI9BM)G+g1x=ktASef_@%Fy-nG'
    '#*{d#Z}Ht+y)()Lko9*OF;4&Z-TLM|09*Y#D9b%?P0v?v!BJoR-XScTRAVu+4KUU>|E3ZLA<kid0<kTukSc~-3CRQU{nx8slNZfj'
    'l*yiAlKFIf^Ut``w+0!(Mv1z52Wwln+26rF;qUiz(mran!1V;G!=(bakGS>O`uaWmbg!Na!XbvGTnyDIx^_Y$T_=qNB<_I{0uhKv'
    'oAnZD)&WN)Qez;vBizx)br7KvY10e*LUM^NfAg@vKZMCcK6m&z6P;YLd)~AUIaMjj=q^bxK-G4gNL7)7Vx+Q3v&WD^I$aX^rveB{'
    'z6=-&D;_`sMA{Py&H~p;ap7kt;7+oK&bWx{<|+8Num&F?GZe;yQuNOq7&si6Gk-8cbS{@1Lh_NRB*Ry|QEOEJlRxV-_$)gLiqg^`'
    'gl^aNt6k|c2>L2Sx-9|?%?wkr)$H|Mg5h=nT$!IE5oqywE@K_RS;6Ii&%hT1&)INF<fH{&lAauU$G4SB5B)+1sw5%^d5fRur`bp9'
    'bnA^ShKGD~9ir>_A(5eC7XjkXqV_^}!gA;l7^0;-UpZe6Gs#stcXDM?g^jct{RVoP<~gQ$Ax!2w<hkFe2ngXynf)>??G!CT0x;b)'
    '&lYn4<t!`%#PMW6AVwuNs64~bmjwL2Gq~(b6^AK#uupSWcI5<kU8<TGwBoWLgXrjEuvW1BypOj@ZeE3g!DSQRfhRo&kp?f<I@iw8'
    '<)w-RX4L{WXbfjJCk&Jg5psz1@x2MpDL@%KsE|ir<AJ3j1&-iCvS*x{XTq1Mqe@`j23mSs5(~Je1pQLDOmokLHz0kX=nKlc?GnK~'
    'v9HD37EMV@vET%vT*s1N9E))aK};2jY*U4z3`4ZJl)N>-9s`6p^T05fh4~vr!HNM~<Cs>GWy(sG-IEg8Qki5bl`=y`K#ial$pn+2'
    'Nm9pSDhZP*xCjKf_)#JSZCuDy6lu^xn&>1_3X(E69Xxe~Z6kBIM~F&@*SyOyM#~1rXjwtu7eJi|UK?agDh|ja?x}mMmY_dlY9KAJ'
    '$4Hwn$9XJ+&V?_|<C&s^hcE-3Hq~$e4Lm<r8_$#_2$`nqDe!nbjqs|>!eVtY`#CWvs!LDbDhtQlQPeZTynr|#-4N%N<N#>p0XZ^Q'
    'rh(<#ZBysUAFFQ)EQwAH^G+(4+-bQIo?hiL%up$6$qNzFyc_PY_$WQujmzNNbl`*<2D`3v#_Lhhfk_ne*O7xvS&l)KmGM|g8SS!N'
    '@s<@lhP@rUH#8mg19HS`8Qg{*biQaj?l#)hg9cF;kuakwcmoYN>T-xs0VYt>Ofs<@1NcOpQuPeYAzD9mVX+BZxm=hFfHBi-u_SN`'
    'FhC&OkvA`$%q@DZnG5@FHtjC<EU;pNK|@xauxc;3=Mg&wN;05plA!~3hjT-iLw6~rrx?^tO(6%9ZtD{HhEGaRNrHSs8(bT8I@D3q'
    'VF2Ls8B=}`U_ZHCS^`P>fIvPe56WqWNnHM?WEV`2MU}I(X|Rac7kErbFv^*^bC|t>C`X5-%UJ~WZ9*Ixb34>T9PLzqAPEB6w-nIn'
    ';34=<E6OF8YP$?_Z-99MBeGv@?YZG5n2#j)muqmvATJu-zGpmO?o2V3gzdv7$_RY!L`wm_HXNNbT3iC(BXht9rhlXA7>lb$T;R?%'
    'TXR^Lj@sG<S4?EP;TWWS>Q|SZJ}ag&9ok?QS~{boGoWo+n28IVk6+2yqDVW6jGVRHqE1@}H?i5qJW0RXJdnEVJ;;|uRwO-S&=1?W'
    'dvHFv<LR*|t7gLP!9t+lDLh?LNl*#5lp`6CO{<X;tThe==cbx$mjTSl1O~*)ixFCZbNe*2&Ztfo#+gS^Z{7(9Ulyx8LMVgGV&yzi'
    'sti&eJ#3DOGG8#{PG=YM&RG<|Oo;5#d=twN;C}>xu@ruyEWk#EsFiOmhJ}d2v>8B2wN*#~0lJ6|GW-kyD3ZTKOzvh>Nfiy0S$6?c'
    'm~q<;erLeH<nA^I6gVs(vZm-5VJ;_eUCtEWGNznGku<!;#Hr#?Tg(V(i_qw}66e(hR?n;Om?FB-#MDfGzxo>9*4O_-UhS`MzHXBK'
    '>No9u((kOkYLn){VYSw8)Q1Nhh#7j=Ek*X$*Wa~YlJCFntgqj;NqhBIuj7Q^c*ep5Tbgy`CHqG}Z-49Mj5Za|3Fm1>q34*B*zRyW'
    '6-tnEb>#k!%E(_QpQ38=fgu~}8_~0to;u_E#_U-DcsX$B+oR$Kq&8hF*EhfBbscb$S8t6eL8O)eE<0ltV7^dvjJ)}UJ@>*@?v~bw'
    '&=E3xpahzppjRSr>?#t}@oeG5P&Nrl@|v3z1KiiqVZ90w?S?sh-&XeH3HY*0u&N)^@`i*|+vQt7u0a3@*C82-@uQUsf>~aV>ug|#'
    'KtVBy2rxL$cMW5O3QP!)bo9TsPeDE)Rf8-HT{AE_>*iT8BT7`oVEGNqiB71SQBd8k3wa~v$a0CYm}5KMz@RaiF?Roa7{krh@tqVh'
    'h#k+`h|EzqH&X^WdU739!kBnJr^a)1{TJXiVDw5a;N#1M1`$D0{0(a3Pf8nbiigX8Pm)>S>7So&h|7DleKoV7h;@2%Hq)G7*=Oqp'
    '0W8uSx;1lBXEpO^n}Ar&GIf2VsAtml4FsXoLsB=vv+cVH{vy&%aJawvs!w{WZ@@poo?zBgu-ENW>$PgH-?)2QfoQtH?gHkms;pfl'
    'wXxv)->$EJzhs-j#sJt#R%bx0K_}3q|B0J(LQ(GK#ect^lGO)Lib}|*>kCMb<xZc=^JX)CQi-=t#LBp-K4_|gnbhC})MpJ&gItQc'
    'nC2%2=F7?)@61YR9L+QGf!1LOIY!Flag4rV9H({iIFA9u*jSn@mSbav1~8Zg&|@PPqR&^!GX%4_ZWhlv<IF(HIe!T%EoHvo(fE9~'
    'iRG60VSb5&iSQFbI~gRj0bFG=$OcVnNd7xEsRi`T2Q;X~wtgprwCAhY`)*m=-pV}l>`blGe$jkMYWvmp%SPDZe4uR+LEskVrG}kd'
    'Q!-k;Gx5^R-)Ka*eRnZB;d{S6vE6w<TI=h7T#B}~sj_qrq)z|%odQ2ZSDvDQr1`F2{zHtHh?-rSHQrl#=1ZGx-p1Bj+Cz?Z*I)ts'
    'baNHh{Wvjf@#_BmUgE|7k7Rnl3;iI|gY)mn^a$#RkuI&WtOXD-WGs-Nnbrj`8@4WR0S(p!la^Bc;p?4;vz>=y@^HWW@Syy#m-o$>'
    'Pnv8y_Q|Z${o4_w<sI!vSe5*srbH;jk7!M{G$zl)y|LB9CieJ#(<ZOLgw*zl1lpwCZ-DDrtF~IbEkl)`@w=m0T{{2RX1CJAA$=>u'
    'FAcqWI;}GkZwm!(;`fP{-Mjh)xk4nac;{x$xWG!%%@(Y-5S+`0`uh<7ol=8Ziep;A!b!|5BpI%N0plbQ2aq*PquJi30B}k%kl*{A'
    'z=NluQkCE}_vAIKS?Hj+SvjK&LS)-9CQ8N$@48Gt3-6(fKlwn4W2r=DbgU^uyiLE7M-%rLZxV8LJX%M1z`f5QgBk242*k|2H{pI*'
    'A#$U`kNl8^m>+~Gz{Ahr2lW3Hom$TQutFf5_>m2gkn)LHU~byT18U$QA^8$<pTojS5tZn3H-c=!W)8iZhFzBSnI+-*BPFn<Wj780'
    'mJyGPk@zz^ih|4`67%9jxZ@%(65qVc$PD@LxHEL`ZF289VC5s5<y3u&CHcm|HCU0x7KvDwZ3N_IJ>W>8_s3w#;DYfxt1IBbmm{9I'
    'pj{Y`lD$wdPgM~$LV>#qgmwlort9l}HOSd?^`F?Ex4!uXV!ieCJB>`u_4R+L5CE;-`%%!F_06|LU;Xz_0*4Hyf;Zg?N>E@Y;Euc}'
    'Z&v@I5H%24idv_NTa(3tx42=+iQ+90gS`@1^UbL`h!iIL8@0AzD#?4ckKi8`NwB+nBkW#aDlgC-TiA-@0~1kleNGQ;XEPpufZgsp'
    'W9)laFfWW$Yp<}i3kPGz7uyc&W@N21=zuOPaiecYKrk4)y(3;kyWzxBsFaf1F!y@g?1O)LbXae7YOhLUztdvh!hU*ojU`s|a^;Lo'
    'a4Ybp5%jo4iULmiK@wKLbkf+Q{Eh?q24a=xSTM7w3NA3Y0NxelP`QwiqBzHnRE&;8PdQ4+?Zr$*<T*$mei+e-p;(k7h$`bHi^~G+'
    'I>YR1A%;xM1Mri`{6i`hKWsyXf_p=~AM8ObBZ>x4v+<!YBMSSYferFTWX;B8UvQtdarMTvWL8Z~suISkiTB9H_o$8wRbBUZ%_aF%'
    '0kz>(=AW}nskq<Dz3L(}s-y2&Ju^lG1x6<9@d8Yucv}_W2N&`b*58atHc;aDQ{;Tg=$+oC)pr<vK1jC@ZD2`VOpGe};J!E2_HZ3k'
    'jDr1npnhEG1J!-hME_DfV^sj#0gs!wPuy}$GFqYwNqRtOITvW(f6Q6n@g@6gn^%vyaP5rD*^cN4Ruu#LEh9Srgv}UK!0rf;o6$P6'
    'tI*?vJ_<3W6->izEU?K7wl&tn%mtK4;I7Uzm7R+`Le432_6P?kJar__lNGy)9Me69E8(owj}c1>UOrLK;%N<TQnq&dVyqMp_xzpp'
    'go_IXGo&O!+q_HA6K$^%hAz3hfW|FWOL&rOyds?@AJ1aB0mM6%1vK9p<PDt#t2sYF`0)QwO9KQH000080JKDkT_*5hdfgTP0EkQg'
    '05t#r07-6iWpZ$AWq4mrMN?lwMK57+a4%tSX)ks$FJ*3IaBpdDbaO9lZ)9a`V{dL|X=igTaCyZ%?{6c=b>H<@jCnwoL@1u_>U=02'
    '8P!R=lVTkuOO&q$ArQ;mp}5g<m)>1U#|Q%A7-)gEMq{)^&=y6{NsK10(K>K}AR=0SpzHsG|4H9_GqXFhyVOaib9x`{xH~g%-n@Cg'
    '-`g8R;fM|FII+hb^G4$^O4!E!&OtaycvNRwe9QwkuCwh<XTSB_;p4;$gF1ux$s}GG;Oh7T-}ap$A59x!G*Ungc^t!3F(sLfz2HO*'
    '?Rs$npgjlv-Uz03wntEHe??CCajX`Or>-3&o}-pNvSa=<bh)43T1`m!bAa0S0(Wdj_DD>#$K!_EZ^Qzn9EQ80WBb{>5kij}K0mRY'
    'sd#e2VBnp^YTec&!eEo$W(#A)!;VXr(1HUVkHaA5b@8|vaXV2DM`ITrG+;bB^Bf*GxD)iw!{~J2hvy2KJs5B&;cm|*5)Qn;i-)~1'
    '0AM@8neBUS%Lxt>1h^8>MY8qmQmeI<l@*r{*a=U1ZogV<t}yuH_F<Av5}1eYlV~a?;Ge0-eHW(E3)t88eQgv-?D%2Kaff?sb#;|('
    'bAJrGKb`~*-Y~wStp~s;cG8O^MXGMU=Ouj9G-)d_gIN<l0qic)ohqJNX)?L0;kor}gvj3xwPAYG3qoxY@FUk|;G;H*?6+knHq5}E'
    '4L`KqSmD^fS3S5byT-f$E4*dEJ)B)!YVhz5fc=+)loK+ja5Z+4L~25vS^5;K&f0L>HMJG(B>o;pUXWA;#cGmz$s`IS5%FH0whkY%'
    'gN<kGXzyv05xW4VFu11}<dVBAcI;p^n)sX@1zr*}`^5HwI05b(O%l5g?;q_wWfAb>&Q{z2h+82GLJ+-Z0<)4KXOCN}@nk&qJ%9$g'
    'yhSf@kq6Kw$uNvOIG=aMnVqoMhJO=p#2dsK3ZY(PpZ6x=sE3%u)s(()YsB?BLDW09-&8DIW2<iyl>`p~O%X*e#*^5A!!v+&T3lmc'
    'l%Jw+A!lXG9@!oc-%yKHp%r@$Fx>i^4<EuBxJS=luSl_E#EMKPhe>3UOvFGp2kwYh<b}bx>CC|KDUuD~h-w9fo&sqi&-UXAVcb1l'
    'a=a8uo%wLBuZp<7BOBrU_Tkb3W=D}dl?cnt(;c;~i1+Bx2}fhwK`GX$Dvl+`4sfwJmgMQ;vE<ad-NsW7SOm<GzAvgIl8Q)RL6Bq4'
    '1Hd>2B*hDygaXODpzORwe1-JpkbPzLQTQ<)fLfMFlGqcPpfE_C5K+PWCGE+m&m%$7N~P9-8Q!>>E#uF}WJn5&)c^`$VR-{Yo6Jb='
    '*nk8~guj6}NV!)(@Sw6a0qx-c=iTR{aWbWo@570hI8u{cjDt&!0JvYncHQbYDBz_Ia~FJYyC&1g!bXCN-U2Q^;Q^0Oi3-VPWX3_?'
    '=?H?BbBSMo*pl&x)+GpQ{F5!y)KvCT+!iYA4qCJtdt;qdfL6VCJMUNSe%_Sd=z76~0N>&5ngW{%VR+v2h?#N-?rfRFFnkJQC0Q?e'
    '(76=xW!3j=f5KZ)6oOxh$EBaOyPr~Cq-NDB#+69qez?xoi28=4^ua=bGooY!F90XVGu$1y3@OADoF-?eQ=B_tgmeSfi$CWM_;*$G'
    'fUA{C#n}3=wcFb4u<j<@92mtQIj*xVn)hS&_yD%(y8ZCD(cRhaZ1-Tx-tNv}=a@a)ZXL8(m#*&^c4>;!W}Xe4xXvyV5t@=zm$k-#'
    '1ER2zsU;-3;02&%R>Tx<yKBcw^bFE;9H^()M^bg~u&bt8m@~A46YgqM#^a&Huj}YOIKH7;RI6cjs&C;$^7ZRE4mepUd$6k7X8l6j'
    '+iE@C@4Rna)}@kKzfjXIYuZ_*X!j<-8}h(;X}+~_FkrsUqbsLEIIBPdHv~(LL>H70T1UnroAVDhS*yLZzqixwP$cqaA~+JKx?ia?'
    '6_51DPg}=0wQGcK$F($ag3w1yLpMHkJAq^}WUh+vs+NXVa<&lG4<<aCR?TRq0U)b})85U;NuwIMAmo3f5RX@KC%KR@&}H#R#%Z#{'
    'h!Ckig(#^i7dP?l4VU_*XS?QT1JB3M(|DT(W^8?($z5?~6f1X&{<_E7i>v=RV()Cv|Gxc%b>@Hbly$ZjSHFIrbq@C6&DJBs$5+^7'
    '>~)WIhW3=5&A(u0-+TlTZ*UoVbL~y$&tHr{@)uXX512n$%>E8$Z9MnF7$Ryw9H#=^oyF|mZ1y+`;a%YB@NKYZi>qI;v&HN~Hd@U7'
    'F<}+>{kN>Yn0@T9XfgXma8hY7ZH)rM;>Fc}Gj}ojoee0y2-%spnEj>0w5U<8XWx9Xn0>@Pm`oQ}UnlhR*TImT&VL({7Jz;K*=yvy'
    'Z!K!hBImWb`7#Td<*(ehjF&4%fr?!~LFVRYQL`TXmPEkPyU(K5^sXh!CFudetCn&4IE>4MHkWGARfzcAz}xRVTzk;lJZNonT3bR4'
    '97@LsAl0!w#R$D=W@>IC3;a1K4GeGYED;iiMyX@~ubVsFA{1I%(?THvzQ=4I&gf1BQ03FnUjaW)&tf23O?OmSujf$Cm;m`F9W}Ep'
    'X^6XCxwzDLN)Hoh2t?+c;bQi$9!nNipN3K<XnswqA&LM}gwwZRCPtp396U#S08BH?&s@TM+N^u*DImb$>NwNWe2p<`mlrHSHIslA'
    '`I-$;p-d>NC$%dcw5c)h<o2q%057MkO|}&|#hbD1J@%j>RO_R~)i2xZ$@UK0{NLZO@3CFdv|EeWf3V%1#q2MR*f&34%znlW_t@e5'
    '!}j(c!2*Q7OKd>-PRs-5bWKser0IjAF))C2Gf2lW-IAr|XkjtkmwRm_;Yv2pQCqghb@@M<agzif{?=_CSk12|VAH<+(q_*5tGW~$'
    'G7?(Kc8PGOGOc7;$Z%z2l7y>IWV{PDATPf~xvlB>VHD6zn`<`yVS{aMA1$ta(*_Ql{guIRAawt<BlryInuI-cNl5@$rYF@+BK?Z*'
    'gj+~qhfXvDphR7RsoP);tnqpY<Ry8`!U^i7IH1(lQvJJ>`AeYXWT6cB<%%TwpETGzK;oZ)Lv^sh4i~d8(aQoi`4JMngKpOB%S|!x'
    'J<<ugdr#!r>el=ZKr2vrBk*8mpRhQLlHMtw#_OGE!lkd0MDtI<MUgH|Y<ui<IRDfEM;-O#?6<&_v)?gTC4H+O9qzSL3rC{jPDbOn'
    'Y6w+5w--f-+GK-dg~_^%fO7i`H1_=SfCVStez}<aizk#gV*d{wtHO#YxO4&H`S0v;3mnDIfye>L798cjFpW6>3Z&}l_fG1Ofj7xE'
    '+>xiHc4SluJ~rH;5^u>*Al*W<yN{+I+ScJTPWb3PL9lA3hlGFp@T5mN7C@Co`#bH!)<FmU>41`+#yug^y-mWQw;P_Ysx<s{CSJnM'
    'b++fbTa@Z<^K<cIC*E*QgYewvF3hPJo4mKNd(=8))uz-?%}I<E!zNr6{0(<dXKOVhRiG;Zm90q6QqMc81a_%Mikrb;M%LUoV4-R)'
    'r5wbA7@XLi9Xp=4{@4b=t>qxV2}}q%wkm;;xwVFFd$XY=X&dFL&33>2&!eJ-WADv>x+m=K6Htcpk8{SA94AdV;iEYrGfIX$lxT@%'
    '$d{U=YoMj-Y8k+n`Cz6oc)9;C3Ro2GY;JF~pS0LP>%E=UGthM0rHrx5>?9m{4m-rc()R`btor;6tlVQNm151R4bKtm2YkfB$n^pn'
    '#A*Mi!|scqI`hmZ;<j<eRUs?P&SYZ5gQT(I_;wsi;4n{2JK(_A;K-yUYpHpF<9EPC^MXVcMzms(;km8oDS9EoO{$uA$=TZorlR;G'
    'WZ*Ec$MG;sN~b6&kHXPGcpf*Y1m86$9?P<D4>LJVLX6T2`#*+-SWS{HW?+vv{iFgLN<y<(CO*SVt?BCk1j<5PTuP0mvbt#|x6ZNz'
    'Z;jb8<M`_~am}A*2_owP5xqp~?8)K@nii`ja`OawNr{P&zkPwJY<DV{!3D$HfC=Nq1Vt@_-)T!le$0*yu+A<pY2xJ&v4QAKeU)V)'
    '_JY<brAi(MChh2TR`HRrf#<!!wC8&uy0}jS%%G>Q>S-(|uRE=slyXd6W#F2!IAPRWEz8=EK+J+fwkV))b?zlYpp(x5=zXcZRYo>u'
    '_5hm|L<t#=dFJtRhWx|bhVWS)hhjJrb^)4&V=hDpa6UuR2v}i(nNovv4?|Q3;0jNoh)da{#5O4BA+kx#1mhC|c0k*RE)d`l&__NK'
    'GAIhxV>=l()G=2|s!ho4J`d7lY>mCmez3N-_G&C;$(rT;@C@tpKaoU>rO-Fn0Y^Fsy(qNQ0g<nfiknQ@_NSuKBHdKtG)ziXEmBmn'
    '*o$sRS}VW@HGtxZ&%3Bk@dp+WEYoxXO`e6(slzdKhI6)f>=@AY##XVQTCCF*>qKdhD6PO)bct52STDM<X1VocsCq1IO|@Xbs_Ht5'
    'YDN`6v^o<0)=n)h<_<_@B~zvGRH35`!9opK?B4~fFiJ)8O5?(vQ%wJ(c&1$A5zAm>LDgI@;2O@Uk`Jv6MRcn(o#DU{RSZ&RI<wVT'
    'mv{}74YFFE(^$r7*sZ4V8Mc+Blc~t%_QQrz;Yx=^p-WunPMbC1d`h-!jkK98uBJb$7EG~7KiUC!4<{nF$e21D3}T*$J^_%%>RO$&'
    '0j#RkQ4eUQ1*gkv(i~&u6w^jcq<B}rY)a7IM=-~iwZ_OEV|QJguZ`(f*Oi6Ut`wK!+A+0aoGaCZ$mt6xrcxNcqRvXy`Z<q46Y~)$'
    'FIVb#!H^BM?{nY+cqErr(+a?d^@3^;OxD2H#&JQ}Pi#zL7-vRaHmFR>4&e!{XOhb^Y_EXWrH5l8hBlZgA9}3i=ze>5K?&*wV0<aD'
    'yr6$BRfMyIQuo+1+dm~+wRv=K&}w%iWu<`--Ip**ekE*zwqh?Dqk(gVp6`M!WRt+<kp!o1X?tV$5!f@A$IP(<s$+66_B=DRK<^RU'
    't3SmN8~te5$BTp%NoaB6`MyjllW%f9L{@+sIDB^(oQ?>rSws3XHk`EY^PbQxS<el~8%T2x`&mc>DGx<e8ihtWA7WA#g)qB}0Mt*q'
    '4gu<*YNq@lw@D$?d8o*0MOGoPGK}YOR=Wmx`mQCMq92^{W09AOw9T{7oc#8gb<OrRE72M))~`XS5BQvBeMKhiGa%n#dzNLiWobQU'
    'hUYw>R-?M`@3NMZ;(e90#%0|!cPK$yB_-%A+OW*N2UR<_RI3hn2yhM7&Xe}uLCebNZ3q~=V8U<W24#@{_->FQf$F1>R$Z!#*dCy6'
    '5bk-oLnK}CoZ6=27&3q@1ahj@I)X%?n+<Zx1I9G*kSohYB&XNMLG2aWOiIY22Ou&@jC?8&LMmT4Wl6+=A69a;O)JYl+!sV#1w>bc'
    'Ij}@MNOpeX0mS=d^`P?9#LY@W-~&-6MXL_P;CzS;F`EGot<ARVZAGe(K<>3$q~sIue`1^3zhw-!8#<>k8707C!c|vLpMy+OT@6B1'
    '<fjeU=KfUlO(Y?<piww!!?v*q;Y8vT)IZp<(Zo-@F||jYcman%NkxYMa=?l1vI!&haIzina1#4dGmw)sWNAst=$kZz@g6&*m=PG='
    'hf~p^RKy#_Xlmh2q_A*o-xrOh2}Yc|;mOXHpg~r&7psd6UAh;odC~-<u0&7VuJD?R$y}43nB3iuLI-Z2y9Vf@uPhVC@6vTW+v#kx'
    '>e2qz?%w7*b+)~?OTSE$B^+vT!gchg(@}J(g<A_=tx9E5PRwv+jVhoXUK4$=m+Fk9T04Ywe23@>IheW}Il1$1Nk5Bj6yAFS46Trd'
    't!vsC(+(fw3yrEo)ucaYp}eZjeZ27+R5WIS2t;jJM5>rwswa5@>@lKWT{(Ui(hAp8BQ9=45&%Tk=_yr8mf<!tn>yN6G=5@Om_K4Q'
    '2*_3+)JUu2xTL!nI>t^l(~HZ25Eir)gbbRHE-;!0gjCi6WnyU6(vDCGNgFF-qyv%i3;0}I3OiMjmz6-(++$3w$luojmpb7_z|~v?'
    'u71~QcNDdA;BA%t1Lwiv%L78aWeV0a`ozdZCa|$M3hGs{l{5|{X2QV4_DFVWWE$4D#RpM0)UchseO7(2wg%TOm8~hqw@{r+HRRi<'
    'A=yTIOV`PO;#w{Yz!^EKxO2$bdmYw3+TAT1{^8rq>K>a1+dJ559k565%gwi1hnu(7&RMIXmOmiMVxIGXk>|WMgLJ}>jqG5WUMz4-'
    'oN8pWpWq_X$4Y@S)fEWE_!In=22~89W1>;e*f}kTX?jC-3uq;}y9nmi$J~(Yi}H{$EvQAoux#57T%QXIL=&Zc6t0D38r*Uda<{~U'
    'f#J~3N-5;zVa^%u!NIuOOO*STX8LoYyQ|zI&5bl&I)o*iW6H3Tz3Ox7&_3hQdE_N<;h7xA3GC<IT#&mvTiEoDsu%zLk?f+t-&)JW'
    'ak)Gj&hITeAk|+7J`mk%LD1-}l~%cL<O7M5-_;_^I|xE>U4gA4nWoVh3v1@G%cjgg2t2x$A|;s!ol=c-#DtkO+FS=#yOknjeXv#%'
    'QC?VB9=DoIK@%nyz^L{a7*prV+N-pIv{|Mk41FW>QE~;^*K;Y#G@7|mS>pkzvCl#fLnRhc+SINxB+}d{y~KP?Vni%Vo2Hh37%3-e'
    'G`n*?C9SELA4iH#0ITqQ0-Uahgz#<j^pS9I(#6Z_pY^oKq;RdWVxCqyYkHBptih{5#8P7Q^Vj9-JS&$_qpZQO1>iZpE$(Houi6UO'
    'S8}p>VK399`Q9SbjHUfWrN;3!^c>y3??}_N1xR`2TQAN)*f2pgY)xcKt<kR~S~0P?!D!qnfd(jAMoZDft+mk&I+tiGpu;s=y#gQI'
    'VB^cu4zE&90^_;SX%$Rs&Te<4xkmGO>IJTDw(*_N6*&Wr1M<1VAfp#ho{=zF2Dd9nqS()*Yk`z6C6l6cDI7yhl!0QxH&<p2Bis5)'
    '$qf`-UHb1D<R?RQhMzCFm`PpN{{M)o8dbg6|L+-!Tkz4#LoQ^fTzsVbvbZQhW+>JitB2xDO<x_-F>$`_oZc=Ywo+70vB@Il4ZfVu'
    'Qj`JA0}7bcrBj<w?js-zFouZ_ixVH@CKiLkQVz^_{Vn|_$%-cqA_`EkfLE8NZ-<&{W)^L<d}9KHMw(iSP(mgngJKP8i2}D8Whe;~'
    '8#O<Mt@@-q34st>KnIwqNK(&zyCfyU;CAD`M2SM*?*nahDxiSqt8ctA{m(XhZl6+q{XTxV<bo-u|DpkWL;R!+%~ssFarx~B+9yGl'
    ')<Pun)&qEt6=(>Mg_eq$xL6=Gg?aJ|OZ-A_hwX1KX20IV*6J5K+4q)P5QKrC>YrVTE->RG7*W;`1M)K$NBbV(R$nC=3h+DoK;_yG'
    '4{xRn-^@P8dPj7WC-W~x^c~S>*cX5G*@O+}Uj#$hBQNu*^A}UuWdD5rmHkGgq*44Ht9IspnBs?xvyX!s_7;B{P`^4h-+#nThS=^t'
    '|9nJcoIeLJ;tRy`o^ky2>6=gHznseU_t9iA`y{xgEB(7_Loc|1(($sC7l>V^=moyK<-E{kt~$qyJ=K>b1O}**i_JdfW$Le>2P;zb'
    'Rg~(hjNr*W!LKa`m2ZAN{}tUX-qH(X0P(@W5|+s1=q9RZxe_9?ej^=rL!C0H>@H@%@MOaWI|a7GQ#IKIng1FH{{I0`O9KQH00008'
    '0JKDkUCGY`^AH070Kf+T04)Fj07-6iWpZ$AWq4mrMN?lwMK57+a4&OZa&~EBWpgiOV{Tt}Z*ps9Y;SiiaCx0oQE$^Q5Pr|EILbp4'
    'DdYzf4GE?p4QVY>2QO6>dG=*BbL_}=I?C98=j<eH)-u7ChbD2)-+lLe=gVX=`Lwu#^9|Ft2;9_-LNAR5=b6U>zP1)~5a`j?QcLG0'
    'hYhL*t$PpJfa4pi8PxLDvart;NwW0DqJWQ8h1{dKG6I!@%GjFu89c=I`C<k)#;C^v;M%qbH8SnMZ={1d1i(FW;Mf*L;#$tpxvEua'
    '2V2P~3W<`CoG1#Y0<R6A7LAeG=P+Mf6P!hgHVtYDkvi`Ac3C8o$t0<)si7>Z)>Cz539@dC^}w_?zN;eXmwq^-lO*AaIR}?|%ajxs'
    'TrYz->361Dys*~TY?c6B4MkD3zzSGjd`T>QYT5ma6t(ah!aLm*NlCZ4(U`%z4{>=#5qVT)-Qmd!q?4Mg&>RCu9zgnJ;qrEOcnKH9'
    'z*%HnD8qyco3ecb{^Zzr7!l9mde`(d011xa=@?QvJgI$p<SyAp;z108FU!Sznn9E~B0g75P+?TgTUfSD)ZHRCRyg1mqsKQpXe@4}'
    'X&r2-_ku^%e@M?{ZbiR`)-CpUl#%IO8i<WDOOJIYBp4f6hn0dBWRqs0Pvb&pnxNim)QIkKqdlXn1k}mWH~#csNN3l>IR6YjGes$m'
    'Xgm%Q9u*U149&AICiGhJGP-qppbN}{LPiVJn%z<C3F~lxmHb6^5a*6iV0nkTJQ&|IEdpzoj&wU^9k+}fpoP5wwB)HNQ-aKfz6yup'
    'HAckBYSs+egEtY2hRw)^LuIQGku{Y`=!5VIb$STQ;LTZFdfFoY$7(|-O|*@Q18l78(+;sn^GT2X?`KOl@JjOMnZc5GzLna{I+ba_'
    'c*=*XqcQVj+HAvAa8&fk?CR(Ym=r+>>F}BjdJRJD<D%)h$NiT^)%0Q5_&B&e5DCXWei<&#=hJ<j4tF)|TE8d*Q#4t`ZWtSs<0!!~'
    'I#nIMQ)6Sgkesko+C3NDEzPptD$aDt_?<TQ3dJp!A@uK_MUxI~-lquhr*@3e`~gr)0|XQR000O8v_y(sh%mFT*#Q6mf&~BoDgXcg'
    'Np5sya&T;AcwbFLQ(s0!FLQEZFJW+LFKusRWo%<_Zf0p`L2zj<YID6*-EPw`7`@L^e5#Pviu~NKY*N}zQxVNjM=y3)lenoNu_N1o'
    'MO&n4Pk<0_)64Be`X+pFnzR&wS_Irg&i8Z9@%e1CG!s$-$=EPqlxtW>kwVAyLi5|{TNb@FC86L-Ln<Pg3<Y1X*nc~QGq|$=VygWl'
    'nN%rt3Pcq=gl-Sc&P^6Jt&*w?7ZjVwXTo+!T?FW!cm`W}C%wMul2qrCw{31jG^sMBZPlEHa8LxI<unL^_=#GP1)bD6WT!mD^=vvG'
    '3fw(M0c~UdaJ}<J?~A(~_;UU`_0Y->B_+CUYSm|?NCb(FF)kBo*Et&+j6*EUv#8PVS_!`I;uh>*+nMFRw$t7)1Lz{7r;R4J`h)v>'
    '==ix7&L!nk;%1_by{Z0yI~w73w;fHSsgNSqjK@C~?F5^;+NNkwY^&N3cpkiR90vyL)i=1F1(z^-`ikG+>EQ;RzpPh}@NPQ0S+5=f'
    'm|b5?1AlUX@v*@!4;m9v_*$eaBuP@B_n)YO`Ub*FNQwNYfZmc&V^S}fg6<m;k4HAt7GCur!lAebv|ya6<=|>EToNAB<L3Q$23;N3'
    'y-Al|t;=~YQYSRZ=Et351f%<R>3_WhHTNGq29<uR?0*MPO9KQH000080JKDkUGD4<l>rL?0HhuO05t#r07-6iWpZ$AWq4mrMN?l!'
    'MK5!5V=rTGZE$aHWo~qHFJxhJXku?+a%3+>Lrz0sa%3)Qb9lX3&2JmW6~Fthcp?n%GT<(0OLkIPlp&K;EL0LzNlsA+LOt9aayQzq'
    '?hYlf3{O4g(x8VT=%F!;qBYPU=~X=R;57dS|C7F%{hD1a<-~^=hPbmc?_=J_@4cC|-M|kSoKRx02Fzd*(NjhkZSbc<>iRH;QRus%'
    'gnWte^qw74h^0s5${yqD;vy~dCya)g>AUj!V`5yAF>*feiAlpp4d`0bxa``Y;ZPj)O`B~t;Mkc&@w*0`g(R|Y>Xb5Od*cWnKegHM'
    '#BomOA0{+nnP6vP*e2Chl-xC#?R(EBjQL)+Sl63|@4CL%l&57f6Xgzl5}Lcm`!X5+CxP9Rr*krHG2f(4*Y`&D_>}n}El@`MO|!fN'
    '>F+h0@WY>%i!VJ3ys`DeTLNbmbt$;-zL`L@y#3AqW4ZW;0mJ3uYxv=-<>F8L@9i5G-`u|O0k;$Q9`%@*{MrC#dHZc}&+t98(b<ds'
    'VgL8t!NK6<6gn`w2Vi@qJ@(t;8Nk4uyzsAR*apQCze7Jn7isY_?QyHseB4qRVlksP4A=3WbbhPVQgCj5Z;pG3W%j#AUF3@5)EQ92'
    'YXG{&^gU;auSUd)FlOq|*%2DVB<FVYGB62ubOR#F_Osyy(xic@3gY_HjLb`8up>vLDy=|XeZxbObDiU5WhbZ+6D)Q>Jm>`yWQDxY'
    'M+g4cMo(CiDLTLd77}j^?vLLu7jGE%6{veQ`uqXx`QezddZvLzJk!Z^JM&}7s0xXuo&hR`y2~{>@-v$NP(29g75cPCM`Yr#cuV{}'
    '22yYw`T;?17`|$(piuFl4hKJeKfy3sF22K{xqTyIicI5(0JdDbHN@h=7FFS*REM11BOQ~pu-&6icYg;5%iDh+!`X82uWk~JY<c_I'
    '7xG*f+wWc*5LjF|Sj)v<Z1B(mmSCE?OI4aeoMs4HDD|fhXF(p+0!F}l_stY8k<H%%xWd0Sn9Id~;N5GF=fpn=U;Nt3G#(uHk6@z%'
    'd;3TGr!RB_fJ@K6cBna~U`G(paO8(BHDNe~=ZHwuGeLwU86jq+T%`Dbh+I*KCWb+&8DZuCvv5o>J-J09A|OQP@h|Kqdt4TtJNrX@'
    '%qQ#-s2c|HB+hkAEj9_gcmWHi32!JSk;=jeO}M05hBQK<T(xUrvjXbrB$t56%mYNn_}}lLqY@rMmzaev>=Q-xOf~><XvoxL-o;4-'
    '|4e>axjd`+zq$CGBQP<;LW_l=ALguM#<hdx;;%MbE^q&fAh29~Wn&7yo??1pRBY5TUhCz|GoNL-ed-bf@}4~!WuC-hfWxSPj4}S{'
    'KE6$#yT0Rx>EM72se?Lq(#ol-lA|5U1W02<o1A@w>&`EpW^;DTHfHE>R`Fb{0~SN#ow5*jz!CL|ID)mxrUCUwfMe)%I-o>ii2~2~'
    'D;)<e>d@wcG^e@GxGTFt=QE^_DPJD<cF+1sZe*?y%GwrH86x|Sv@?771YP2gC_2LE@6_B-dsu_!P99UJJ<`Orfw)7gAXpk;I8Fw?'
    '!aA~r<G8rQ?|5z5Y$+)Zv31VlaM0V|+wb?3V#E^1`8Az#>v{B=_XX;?uIq#0=hR^OCC-T54IHya7=bUofZ4p>fQltY^jcbSk%dbl'
    'Ku4756T?!GAopUfhwqr5ajVO&kwrh#&yn&%iua^i(d%luM4weU?y*GLMyHc9c<=zYX8et^-+MkdROHlyVyx-GB(ks$k8J9gZBE$W'
    '8)&DyKpQCPS%^90jq6H-%V?*9igQ@BbIs;ywx;<6l-KojA+~>X+CMp~2(i55`;a)pJ}D%QnMPVVEXG>;c3rgX_IgsNoh#2tM1RAk'
    'Xba_~XEXl$TR*%s5UFX%M}vU>?a|2SrmdH9u|8;0o0Po#em4nMtcjI`NA8lJ=!jnbpkJBmal8E?P6+*orXCQ_Me~bS>ui70KOB7a'
    'i&(#un?Es0)@1m4>x;i}O-`#vyC_R8ChZja^ODj|3xQNw+KIvDT*$lu=cvj>UFtZ<XoLVqdCR>UhGeSSk@yul?<SL?uZikH!)K6S'
    'B0r<_J=`FTDi-T52~^RlaigA#r$*euU({nxZK$A2kTq|^na_xm%ymG<<5cy!?oe;ctegf<475yw)eMh*64A(ZFfLT_p6i%AV5p0h'
    'XN768eL}{vW;@X0;3^C56jn$kH|;2J$do4tauKPPox^bV#f;CVo`E!xzt8KnqMrCZg9Gdgow^b`If*A#7<}8bucYLhy~4DM9PFyK'
    'PcX?oN%JmEzj*42IK@GrJ?5RYXHrwUabV=o8}SDlaR<gE(6(TV^FiF*+PwMHuqc8#2}LKWZDN|=pXG-&+>e5Ns$sLK#`*g;Pg6~_'
    'wUOrG-W0wkW&UculcY-WGi!bXFZ#Q^{t0~4Osh$0Z#ALd=aY!pqp3Ee?3z*!Y)0Kk!?PN8Ysn^u#od0K>~^Sa)pjx@;LLZVGFd4s'
    'W*(!Bu*fF3L+w#bCPdOGAYQ=<tHc5uZz34sDN7qV*iu7qqdn3eLon4Irfx{Rb$=#d0JqjGM~OMiBruq7H@Wn?6{^M39a*|~b#0-N'
    '+`Yynx=&;F*kZMv{azbpJTOH&Q6XWwSvFp<A}zK(kC1riLbXL#jG0^xRo9-<T|=!|BtFI{Xs>QR-ZnzGyz4AcFg}DYxF=eAmJ+p{'
    'nUvL)RtThUDw-sFm~CXY9f&1rajS(ZslrrN7CXiCs$u_H<0xA~E}W5ue8sC{JkN5X`!gBTGzrh<uj=zvvAhPAq;4nobk#l~p6zlw'
    'MuF|2Ls0g%e4Qr|HFqlHi2~QD#ZIkN%;$Nvv9jw7Zm`2JCSl}<2s4bMlz&al1Z`GW`d-(ujmyq#h2QF7y$w7XMz%-IA|omE>KS6i'
    'Q6PaD9$og}Z1?#=Ujnw7=me5#l-3#b-a07CB9*sNPg)sfJL5`p=kd(1?nY<>&9Y6CdgUBrWQZ-cB;r~dO%U1BR29Dt9kCK&Ol)C9'
    'SL&CPoD}OOK|n(TJ2;RKL9~YJaJoWVEHbQ~Nc54F!A#!bnT)t{W=+HmD0}y<XKgo`wVuhW)E#d~#}w|I^+LM;dn;Jae;)6o^S+z+'
    'A;09hgF8-D7={y|hpId`^v$U(3j>Ycl}{mgC=^VAny&BpYrK*~F>eZ0{@4K9yoqlk?r>Jf`)R}%^Jc!@9r04L(kxIy^Q0PV^5_vN'
    '>7s8(z-H#%65j9hH5wETIu2rk#w^Uru>~m}eVl3Ir@G94zA}X<xl0-O=$qLm)c{Y9@6(_<k_5KZ=T#BLBdG)`O@S(FN+NQRQ1Nhp'
    'J3EEF!Qkxu9bcg(mD`0iZBA5%n;eHE({%aGw5WspQ_7bR-;Z1T3jgm|^i)wHk}K_yUfJ}zj$M&dJezV|ohP@<{a(3GSihy~kOUPi'
    '&@4IJ(BvFeFmig-kzUs03`~z>b|i`~H7_bsaeG+VYlw^#^egolTOjULvop*37(CBpLb9_}IY{_@Bvu9?Zl$Pa^*6Zzul^{KeG6Ib'
    'Qts}xxlJGP&iV%Xb)F-6Q<sEBj%^Z}B(=13*x~1!bhFrRl<t)_TdVn3dC^pj5>Hy9MUk&c9=8gx_NcXbb%HHG@@+1mdm^q___3;B'
    'r*c9Uc2e1+ZO!BUE&IwUPn2DpL`(?;VwcOJWdtc;f;7k;@rcVW;^~d}j%vo=Leg)DPyY{4O9KQH000080JKDkUEBjy4^k=s0RN}}'
    '04M+e07-6iWpZ$AWq4mrMN?l!MK5!5V=r)FXJvCQLT_zDZ*FF3XD(`Uc<p`tb0f!<*zfyS^dfsAU=twtwUQ_<SRjdA@)iUr5ZsSi'
    'Z|x3&Au+du8E9s}593fJl`3(a71v4S%Uw=R%33+LPiN~+j;_i%vJzJXivADyAISX)d9S-?rhBGm08lH(mx@ZY1O`2?U%!6+`hE3l'
    'qua9`k2G|x<;{};>AU)Yr+NB3eySWF>n)EA$+2U1$()0Y=H9wtuy<(Vns#cOKzq4S-m&|h?&RBcS8QK)9Q&-QA45-D9sSg?t%h;Z'
    'fp2#WQ~y)fwu0x|_8ENH*IF;M6TqdaUFeQGPY!g?GprML2|jA4@WUf~ra7(7JbCEo7XAeYtruH{(=v5vwrQWkqh23?nSFrJbTqfK'
    'gx|CafNNMUi00D2yDjV=FagBpN!ipLk3oTlw%OL5dQXQ2h?!|??RiqU(Cf#?^e^<In`Q%01DNom?koiaG5al}t>+`e1Jdo;ZQb0m'
    'tz+Zlz_T44$?s@qhjw?@b^E#-KqwRzTx_rqeIo={*{W@6PCI;|Wy24aZh7uP8%BI&!><dx6})z1VS(J4`af*FSRmVvYvsM&Ez&G+'
    'Rx6}Ye>fu)Ah7EZhJRB#GWCXiM(&X8fLJiFdD7N<UI!i&=ZT|t?Nhy7wpuz49UdNQrVCt_BX>$<aDxyAY=D0OT%&L5FuUwa^P&gP'
    'bPKyUXla&3=S4sFbgNx<-HUs`ojqXiUK<$qu5qrn4?KsqVUK`k-u8eyIxug$Cl(MIX4`P9+V?MTa%oG?J~=V<hlbg10Y&{c{qI%X'
    'I)R}K0dK`bXLB$C{s>IF^+In$!|0Iz{Lg`TZBy5*ERv`2?3v!O8mtij@ZV=chW9z34dOQkrbV(KAc06v=&xHodpyOT2SC;}lAYWt'
    '?ACC1H1i0$r49FB?2e(CNO|N4GPhH%ZqA9#@4|XYZhp7YXiCi+c84T4Z`60B)_j)W1vZ9)3)3Dp-@R9>H!AcE_CN6LgVB4WI==er'
    'U9z}Fn&YeAkgq-(U;V9hLb~ItpAv_CKHMeN`0{ssiU_p$`it?^&sqcp0P)6Gzarb4q&51Iw8mHenV6$bNaazpQriwtdt$hi^PXn4'
    'k%e5{+YP=xWxPR!ZI*HVI#~=StI)+BDf$fN9OD{5{i_ehmp|*0Bly>*SpOI>JpzQuiJ{q~ZH%veV38Lc15o?)0)P2{VT^5mK;G$J'
    'kd8gR{4F0xt24g*ybGWMiJ#2|%Zw1?*yjudO1usHCk-y^IendS3n4@JcQ{X;2r!-oLm6NGokiNC{|W<ObVeGo=_04_@vDzCI=0Kt'
    'J-*~_FpR=Ef9*AKq2gCY%@Qf%mz!)|<Y0Yyea9kJ-!y6OrtT5gjy7@a%pKVd2<`k4;U8QRrX~MIvAD2WB%Y&LuHhNBm2cUm?YM-p'
    '5<>&|I>!Nh7a^VG^{(z{W;_2TyuMfjTA%998axkyzENZ#bd+ff4lbt%oL=AQnfkO~!dDYpa-;)_h@CmM3tg=i7gmZs5$L1Wi}aBP'
    ';*&jCEXI-N#1}!@J*{PU7kLEdWAY}0b>e6jus}gH%?X0A1Ds>(O*+YYl+j3(4dtn1?8RQT^fUfW603q>oP)pn_1#)?4y2v`oI#0f'
    '4p~|J&HM1@sT|0?MQ+4dK0rZUvcUXwkevOp^v(4WUpDKWLt3Whx;3q<-x*Ny4gDVp87zE<Y}KnMqIL{mDo}JT$ZMb%IbO{s-&q(2'
    'E!Vxa04USD$S;%Ld45G?Ud=Q~yYFc9%W|=p2|EG+ZR1pgaBS-5#PIa4n{NRLbcdX1z5G&!xZZ^cs18U^YvW#s`rI0Merv#%-FL{+'
    '%CL9-oD7E|co++%X{!TUBxq_I1(WTOxJ*Il@fCn8R-D0`lCas}<P)$y>U*AT5!>1_jn<1h1I9A)%-jrxaBe7$kuo)7&6T3R!sx@Z'
    '4h)@~0sXpOzF1hzlp-C&ctWUv*t(#&64&@XP-yY?kSvsd)z(F2SNd@n9nJz9kK7w>&g(98CE^aaWlHM{_&5Sa`VxI_@Eo{ei2#4V'
    's9?GFDgJcKPZo>4^QYw4w!HiiC=bXwtrsxE`7@BO4sko6B)!P{;(^>6M6l<Z{Dve1S7FUBarxmtLt=9oBQ{$u;=+sprF^j=N<<MR'
    'e<Xku8Yv+nAgy}@Ek!u&i2x>S0#GCn!{@`&Af}lN`DCP$KSQb8wJqDH`AR@@SMM5(?jc()6^rsTWO&bkY*KbR;L0GZCWe7$c(`ao'
    'MG{!o)GR6raQV%FNC9BJ63Xm|&HCP4e7&5zoJCAPiwHZ1utzKhWR&)j+wj<DIiC#|Go?mlul}I2P5$R^NuyHUCiPnNv68a~H^Xs-'
    'LqQd)?}lSdL>Ors%>A3fzQ&%!kq%j4C5||i3WF#b!^ul>5Q@5q;w-u;4nezf(XMIV@#h$3PqIy-s{2q{{aq8VSIhQANermOM1p95'
    '{kPxi=}t=ng&?}$aCFyveE|66)*x+@4zz{Wi$!rMEEi)s5bzV-%0tO;n=V&LGDz<U%~p$ZxR6zHJ%yT-&3qG|i}IqhNHojnB64oe'
    'urhHG4;`e9{(uTurl8Q>Wp2tnLTt9a0GoOE`}%^{F5QSJ6-#SmTX$QI(W6pe8f`+}2Gz^W?JC9DiwimvreW!Mc%=)v1njR*K)?aF'
    'Wh4QGScUSfq<R<?dI>{ZULy}}=LKi-*+<B_7C@-htV(ghf6!P^=nV;Ed$PC~*?nc@Bv@gY(!;H0V=V!U4a@IDXWCs9d!K5m9YYxI'
    'w%!B%vWwe6qD<vNLcnnqdxTd(7mR{Y%fuL)%3Pc<qbq9!T{@&;gZYp?p-W5w4w)>vHR~pNH=_b|NKQ4g54;$4CEzy6JqbgU&>f^S'
    'Xq-A#Ic0ZK%z)4fp5~nBUV#G7MM)uwXwh6E{to7gV7@`weUGjr3&7(rmr+zNfv7&qAA^A#U4bzJ*6nC*`z&u*7FFbwUX#7@ZtdA_'
    'ZU3;z<T5vr0ezfoh8g`vH_j9GnHj4nzmzZ=<%iGSZax+P2AgbTFHVF}KWqX{&k#Kkj-W}(+9pR&w#pNsZ`L0@YaCW9BIr<~jO{E@'
    'Go9^65hp@qov8Mm0au;_`zOR`zr1ySw{~xiu11>)YsR7(AK6UlUw-=IU!b#_P?ukJpKZ^%^#%4qZ0!mCMPLf#MX>+=r({nvEK=`#'
    'y}n1XcMZ#MJ77trf%f&A2<VWbGNs@Dr+>=;?^+b@CK$J9TTcUa1`5STbI?D^qoL17bd6zfCWbM5{MY~czx^d?XlKN?1V|QsNgV`w'
    'Hvcd%zY)13u$bUO5`O$E!rVP1yKRFS4i+sepb(HOWEYr}ow!r4u93U81Bw&IcO=0+xkZ}jUtW!g{=rSjc_{Da%H5oLK4gWNZt!Q0'
    '*5eX4w$Vo?2}V&HU;d9nQXRbumenJI>z3q8VDi+qD-HBCKisWuZ<QO{<N-8+DVGK*>yF7XE2~gA(liu*$6#ZOc^&Z~-+S`rNyI*q'
    '%yE^fGo54U&-$)s9AD&*bni^ptt3Dcn5iA<W~w^EH6YZPLS-t!;(-mb)puMQhGHA|IIVB&-k_@|wGIB~!PMNzv@jBRWS?gywvXu`'
    '6W^e)@deHhhU>?kP*0)3vf*Sr1ucduF>+KZqQvB;04Ul)Eu^$R9k_R%<<X4||76kuEu>Gv-soq<IvHR7s!yzrG5UK8q}llDFG0&0'
    'Uws6kq17?QSMT*nd-RFHqY5uNqkn>5&POj>Gzjv6)ybtW*#hOV6f9ESoyv{67+Gj5#pIQ>s_>ae`dcc`PFCLqWhS)ZgO!shfgoCF'
    'c1HhfovbAq4$%b?*Qwcxu==RoWg;3jED@A;s9&ozYcVK0QLh$<3N)sgZ;$!51jnwgRa1_nUwpA1xaTAdJ9KzuQkXMt&rJ8*401ER'
    '6Q#|*LO3Wli0g|uKB3=&fa?LZ^$tzE06lm1^_`hK1epuZ<k&su##uzD$gXlGz+|?aMY8f8Te1^n@evB$1>Y|lItGaErt$5@#i)x<'
    'wE$XucP$2e5|Ps+IZZiumAr_<`qnv-sh}9||H$Vwl6|nfMm8Vq=W{bN-Eo+Ga(!MCQds`bj28G|<0khv<ubvZ|3+*!oJ}ArpC|EZ'
    'R7U&W7fHdU8-9YAp0Hn1mR2$#<+=TZ+FCA?#!|0>WBw=^B4Nr0lRZXY@=fPSND@woQ6|}cl_`Do;rQzPVB6voheG3h!u>O#z>Y6J'
    '@1e1`;87imWV@i=(#)PaWWSaxkO!dYLU-fKUs}YZ>h25J^E^U*7!T`(G^H$o`3LE~xf#YjcpeY2-D3XVL(A|s3czFCEJp6<;@&;>'
    '2+VLa*3`im|G&ffUJ#S?9n4|}1<yW2<#h{`SLhBm@4elF1DHzk`*;6}pjQ?h722sjmn86KrlVR?3~!{iiFvq#&yN3DOf2vNonhKU'
    'SL<c7^y@q^+UImphqJXF$*z2%U%(vQ8qgOCyW2p%VgA+tUIcPe(0ABxLzXplhi7qomn;sW8Hu5A3Kn0E4`-b|$-Q-Bc%9VJt<ig1'
    'q`5PCx3)v}cgB~$sFA(;cDYKj2S9}*%;4SAEbRpIavS=op`Yc*z1{KEKakqJ!^fi^)~=O@%3<%>ZOvp^s2Fv%l}V<@uy*?<6`U+R'
    '*kv#Cv{P624ul6&<$W?ijP1)U>SzNL9Qd{i^9qvJPh%0`X2o79BRJT~DHv_Kg4ye^)&`_dC;*lkg}jFF0H-zL<b(`Pt<BOy{WPm+'
    'XHNizJj?+w+#1;iv<sGfmd%A7%pKg{-JhfRw{03{aM#F_cyrITP4^kwUf`wuM&<7Aqq*QYNFoe-zI|A(&dsx34ZhEj;Zyiuz?|`='
    'k31VSn=)b?%R~y2j23h0)I6pWD-iT%Ku{nW&*2IPx8;vBg1|SOFo}Nns1QC;(f=C|G|CQ)sEUCxtiFW-ii7j%-@?~hKK=cUW5}|_'
    'lY;C#IW~0j6)vSj#PQt_>pKC~{=2Pt@`U2@G+c)*VMvku$I7|h>U+`TM?clOZ($B~L>ftB;Yqg|9$&~l|LQ|fCPpuNq&>d+IqD$v'
    'g#u}Iv<s?<{0D<%nJ+vCcC}4IfzZj2oU)YLufHH(2aIoxfLda~E6ntMK~szi&v|cLaAp(J9iy%cR6mJf!KCDi<olQt5~`G|G+Xru'
    '6r{Fe_b{sH(42xqw=w_P6N2~A4ks$CuZNjQ`SZXh-qp_YXZcll!2NAY=TYSzn{@I|-YlMW#3(})fnI)<B<2`1kP$C9k@9y#Ct%(~'
    '1QR_#>z(DeYHCK)3TUWy#qU{><yl&1tin@VmWsoL5-GP&HP8jxEXK%})A~YZSwbM1!o-<lmc&cw{*mAF3iKRLd5P#%DRjS05cshP'
    'v#0evo6X!J0bQ@9=P%%Ak@I9y_EfnoGU}O9vtv+o+@y-U*{AD<Dfymws(>f8gKg8{%ZGGEpTG~MJ-&SD!J2g7FMJ0(;H7~MhF@wv'
    'jfH~;Uw_dj=lu&b1Kd6s7NFGXt_zX~?0}vSR|7RNCgP}!oF~pM@KIE842VZHMr;V;Y^YpAZ>SvB%4Gyg5(EMKVw~#fF6-&s=F6me'
    '6iv}ln`C}ELSTr>e&298gf4ZCccw%Ga|1>tst6}p27U$!x4$XTm_{TT-g;<uhuU72Q+T2SI}}?gvsq$FHpC=zT;b2A?tPVEBZq!b'
    'x8s3d>W6)&uYqO`4;L6uCxm|0;ok|lV}VHEBg>Rn&@|f=cA@6@^1n36*7)+%Tw+KfAu&8u9sL=QDc&`iln7H<S7rG`pCN+Or?bwE'
    '6Z(mOZzyGzB(Wy&y)Tx4Crwy9d=@chGq%nERn<~pY#32c@Bk0$MoB9_y8f|wbp6j3e;Ba7{8KpU=?=Fcd3&OfnKv?}a&0>ybxiIA'
    'wJvox6ig}%wOdYJ*_0fjuAQ*H1BEnP-kg&2WKMj4ZkBZ)M&OC$X-Z!2uSeJW877)5a^MozJhLP+rF};SWi43XQOR(4m$o|SAE&iy'
    'Hg;?GpcVBuCbg;^?rl~YnNn3h)y<?vd*$Y{=HvZJrWEAHp#Lga04WFeu->@8RjD<xyD&R)Mj+dj{c@wZ2ViL0BTscq2a+rfufvIW'
    '=HU8#2yed<E(|gNg&g~7S#oI>mZWBErnEV}{0+KE@7&4FIAgVX^BD(nzk`v&?9G{BY}ISc@^0-QQ`&+J=`+{}4QnEdxcp!aSH|+H'
    'thMrH{Q)p}b$s;`P!qp?X(gs<U7N9zkn)$<TuP`|#gz2(b@-9KIDr+p(mowWN_n3Ntf-DRq{PxA6O<|C^8{JoM;57~0&kFfK1pgF'
    ');1qzO89S5i$;A1^v?QD((ibhI#a@bC-Q45C*)Yxt7_gudG`Nje%hHAGUbKYpBB<qz1*Z5<Cd*?DLdm{y}C`??SXJjX}4eH@b*m^'
    '-n0nSwqP%Vf08%y^4>n*%C&AU1(kye2+Hkp<1sYVal$p{;+u1BB2%&;Dh-)VlC>LTj^(Tb0jRm59ALd?j9${9-3KHK)BHE|^Up}H'
    'Gx`)%OV~F$q&>d;c^{sPFF(7;6$*vSzk>A;^8HlXvlMytbN-W(pK`OP)@g=WGI?_1$+xJ9!@c}C(ThXb{j(&Sa_C5lT61XO#g3^J'
    '1s~Mn?G(E%C6^$lpi9E=#h5~ZW$O83nRHSpc8po{+(eJiy`JD%NIW7KJxT&}!pb^6sg}@D*xVWYaF2ZT;qLhA-9vI8{`|Wd$$~YP'
    'n_wNMhfd`)Zc#$=c$O+(K{}VF@Phi@qSZ*Hh2Y^*k<b%j^3n-@UJecoW33&ap5Oyh5KJEXcR9JLhvUm%H_6`k>f>FKtv7Nv($4%v'
    '-3ciUXK#YTS-0ABa#v)j;*a47Mv<A>!wWoh+dq>ui9ZEz)K?#lzQk=M&Ls&)V|lzJ+V>lN-=ZThHm_o4dxSR_X543qKdT+(;`Gvw'
    '7@MJC(Nlem*0{*Oxk{Iab|HF+V9v)^UtrXGm)za0f+;$|$1QvbKJs|GSXPP0$>TxodH8_GRu#c*%!+8!ShZU<TyLHn>t3r<Hcc$C'
    ')n;&Atj=WWo-RB~3v&ncZ(LrT3*&F}qg3~1ju*9wRi07eki|gkJbCgo9yZ&i$N^~0y|BQt>seCiknEXZ!9*5l-iy=CK7Ta&Qp21Y'
    '*v31fUt1mSZ@)F@S;LLzxv;K{cBUC#eC*hPP~Jws$JLH?BqQKbb{y@ZV7T;eHbQ31iHSS{jpWJGkajF2N~;?AK>aXj7YEm+Cy33O'
    'y#e}8)jspHUkZlRGW%@|a#D)Rzw(&lHR5wL{~2R*|Mx<1%Tt8n-ne!s?)9WloHW*GT^%tl_br9ug7R}xIIh|G`U`T(LP=X8EB~<v'
    '<kAA6$+0*=#aCrTHb=kiVp#3+cU_DT2;u9mK7y|pHWT%9wlHEkdLX2-uObQZb-CKb3f+=Obl;nh^cbk#V#ed7&7T_ya^Mpw?}rzb'
    'lPNv$#g3>|7h^5~MR1gJt$fxMI9da?!!kOHMe2CNM12pZ%LDuA=NF<BW--h(qc1=XqZ(BFse&0{AcHpX<z#X=b9J&P0v!NVq{;Gu'
    'YZ)S()nak79?0=l+83Rb7`5XnOHeT;Q;LimM8b*^ZfYiLh&xUmIl}C}OzG|Z1&jq}YmM-3yrk+kDYjAK>6T@6NK$P!iJN~`8gnkH'
    '5%T4S^=kCCujz{ksG)l3H&`mhE1$$-eiLm&HRc1Zk43P4OUR`mL$yXdL8lc2OuTMOk{Zi4RT!LK-c%eO23$YgCDqXnYsn*3&a>iS'
    'E|-)IJBzl<(m>T}E~;rNHMgZ%G#7$taB{Iw5Woj^-)ZUlHL9!D#qWB{f_IRvQ)PBKU{Im9<)G%4MPdsP*F<$_Ix$2r31YGgQs!Eu'
    'h1{1U50SEt3rH30qkt~Y8g-#X)_nRgV}_q^Yl`O~)Od-t!XlV~fQr;}SfWl0wD-hRjtDX3ie&z9gyRx4Z9JdP&&7lpYpS33z(mp8'
    '&-!*ZIj9{LlZs`VWJ-rLeLV&(S|KHY|NqtM?XM<<?skga9@WYxuaTMb_NBPuE-`4L?k-lN7By({2qTd6_=lvulfBW)3-V5X^qKd^'
    'pIN8WGeylZOtYI@Ym&O4qBVNrOc+#|VQZeQ_!W`yl6`bC+eLW4YgqZDQbA-={))fS!voY*Tf%fTkaRpi_)efXsdc54K9&_ZGQhNh'
    '#N$gFWR9K>%KImcXt-lfYjq4PPc)}4Rv6!{V?FGZw{~`GNk^m-3=x<%erD9KDlvKDgd?oW#muw`WJ2+WlsQSRfG6sCeo=T|6{5=)'
    'iw^|K0okvSY*jdu^#Jxa+sP&B!V|368aoY!1}rTu&A^F<tDvW-tXDy8dDSK?HGpI*Rya~T+p%F;KZ&2^Q>l%L`gS)`_%!(-UzA5r'
    '90PO`_y?te3u8l0xE<%XK}3PvDA=@s5Ur}CJ~F2eUy<6-$r{RXky`BG`cQ|cRi>f1GsQz6m_nPfVevZ`Bxf}qoFwcJWs)gL2BF%U'
    'jZjJ;lqyoFwh-ej;}gKMo2RF~T-zqG<VKA4K^F7$lOWWkop}zhj+aP(zg*C@h|h_nj?qSGq#e1oiRVu|n^FKP7Ux%`5*g8?<dsP1'
    'FkU7olqJ)YEs5uHQ?WgB-I9Z9YPk~i{-MzGgo!kDS`(CKj0_Se&Fh&AQ@Wq&@cA@nN^eZPWzQzXUa15_wpR$&KME0cJ@GYRDkf|-'
    'i=^9Li|#ycke(N2e#c|CQTi!;hANWE%IehgB)uafDy<)fG^F+94oEgGjk`b~T3yZ!io1hBT^#1r1fS;plEU+xnm50!Se7ANmJ5$#'
    'oF@i#%B<6ij|z7k?S!UrQKzvnEQ#zuJvgwM<)$Tkq+G37tv!OC+9w`NL?R~(w-8AVxvkFEUug8=k+7y;fuS>rLuX-`uqOKTc!rlU'
    'EI$O+X;vD$<*Jf#9PP|c=e{QEC?UKO<`E(PKgd2}naL>`C{|qhx``-~+vd&Wtdu`+B1-7*+yon9s#Fx_b56@a@%J;yWiM8&ojwzV'
    'e~P$2r^!P}<`h}Kpbm5~(mW76;8>%){GdW!BX>cmIM^XuJLTHF3iU7G4|Bt5@|GsL`DZR7v07mJQ?>jUw)tySgxIvZTmEfYspTN{'
    'G#7~10KI_T1!lOxwO|-JsW^`9@GKezukHZodD7DySC`&x+I|HIjV3?RxWqB7uv=+y>z>9RSiD1yS%AI2C47}`D`SNmcf?00rhTND'
    '0G3JxtljX!vd>JteWKs<e-dLI&>85vPGzd#M{p01e;wc*@p3>#Mi7s)9Plskte~)c$36?{fZ!|Pcj+x!^D_FPPdEM^`#Slxpxg+5'
    'kAGLaNaQyw;au@|gD0uo8ZNZsR~Y%%zJ+tK!F@TD^zrN`M#ZpZ0KF{9r!%jRlZ!EAtOYG|Aw%AG?3PYbkmBVCBI{rcOQ~X^Mat{K'
    'U2?$>oY&bMhm5%sYo!!mw2V?Y@t!Ax-Hdogx+pO#bu9G7UuAbxVN0$W2<cs{PQn(e4|Jk~U5ea`Dhp}?v<`&3_C4#?fCKn5+pw~8'
    '-?Qd&!|z$&v-V-4Kt#}LtXP|fU{Ru=E&`Emsu~8!NEC?S#H);)IE?Vo)HS~sm?0NBMi>~awOU}bcXXCh#>r0+$2uaGeuj5v${pvP'
    'Mn^*h|Cs^06GGyY42I=ygyX_d++--`6oX{<Mefs-d2jSN@Fu;94k3AX>b=9WK0If1*`nnHT>75pT#!MsoTNc<#tj<qGRf*FYJqZm'
    '9_iOYS9e`lt<aVuMtIdbAGM_dsnXOFdS@Oh+0*>`AHV)&m(+IX+2Ygj)vvVh)ICLrxnwDGl5Eo%y@XMi<Ey_h@OrwRd-6qmES-?5'
    'd^u^!MD)w4*x$!{xqy-QU+<Hh@ztmMWV>A3AqS)Pwsu$rrM=PnctHDy{8~e~C@!l$mh(a7vC)rO^gM%LL%1+K2Cb;c+KVgCIt8t>'
    'y%!i$C=-%RE!5wiJk3dUb#6Lhv~?p8JJRGxn2GA?WZa;&5-U-M{|0#7H^x`*cTv;wi{VqkWt)tn>2Z)QSs<Ih8a|t|hq*Ye9D)K{'
    '*&lN=`DZ24X_XQ;V2etG_B6;oO)YvHr9^n;0G^5Z3vx7iY4c^lO0(YI8U0o59xx^*w+CftyQ5FAV#Z5cJPBMXkqf&~&`NLs-%Rqx'
    '3B_;In$1Q`1t~copN>AYRtn_a`079IgPwc{bimT?Sh)a}?&j#dx-e4BG<Vrxk%>`i$ClhY37;afi{BYTiBEuLJ{~Bp1^9x6EZpG9'
    '@t{JKXE2NJpz({g1Fo3ozkl~rax0b(@;oQ(C?PBHP4-`Y`tje1V<-Fd`{n%O`uz$p4~Vo6fjn;?j{c%arSLEIas=PNeQ6UbqrhH='
    'R;wq~Tj50&c^sYJe43@@EeV@UR@aD1lQ1dN)%tXA48}^gKUS|1<al_yDqfvt!%8MDe6`4VA4UB<Iqe(7WVe>Gke!Ehku2OIK3ee0'
    '!nRpG7Xb8+VEOi8TWG0pfj#i=;Y|nknxC}jwXOHK9&+=!Kt+Eu1D@K3od_$(u&&2fpS9-wb%q_#3v5|#6w^HU&g`=!m`XLeHiOYE'
    '7K?u}Pv7lzMxXVt&Jzyl@^?M|qRUWw=6AaimiJCbL}R>bSQ^dR50mi)&5>^Kf({X=y>UKtbhmF(CZs9&5vwRrUgLa5_fp_azr~Q{'
    '0JDor00SFHSJ|qOe{*ZV`Y4$8$!>cHyDJXaVkLXlNbob>rHvVe?cqZ3%(Fes915D=kllwGj)I{b8g|JTXQccOiao_xuKMFEPBek`'
    'bo7ahmEg1^P(N>GLM-@SdB#FxgCB?Brfp8H+=YXPC{~i1OdoC(fC4?3A$_CJ1_a<=-O~&cH&)(&D_}I8YAdX~Nm#xvuRS^!J3o<p'
    '{cw^Y6yV47P0(;LB2Q^E`X|DI?OC=B9WfCy`jWV)R*_&b1cLELLU$3fOG=4hillUNGzgrN6HEafebQy-7H=Cfy{7I0biQnJ^v@S~'
    'OY_x_tQ=t{SGYwEa*PTLmgMeV@r*TRxq5o}+aBL%d5QEca(@>qM_FMf5ko)gUvTSR-5g^3G)Dyx?Ddx~FF52b-R%(#!A<0a73OA6'
    'TU(J20z~q5n3GPk+*wl9REG^Z`Ni9Wx(6p-NfO?D%Dr!H7x0wsJdy6JdDtlLljcr^pbL>~9yXix8Y$PdNprVZt&m;#Lhe>8j|i_P'
    'QEA8*+DugqYene{y%8xGE+rkuZXJuxd!&Ky&dJU#%*hvK3?r4qC*K?_9W$MDBvpCuV?47N{h{&8%_c;jgCcH1I76%(AMu8kL8zVK'
    'CC6br5wG>dnZ1#IE2ETCxHQFCAnt`$*FKASX{*|W4ue&O`RIWWG23tu`j<BFzMwtAwo$GifYrkG9VVlwGnbp*<TZBT9{UAvkG7qN'
    'kGHcl+tC#6*H5e>bt7_Z(&*zRo{^<y1nP~rd1v?S9x??f_j-=4wK}=TZAqffdSVVxVtNPb|I!OYd;Cf!<-$`ezNkAedsFfks!H>V'
    'b+&^#dXXEMBKNH(Exx2Xo9W&s;-R*AHiTP~G2(DLeoeAi{(KP&d@BL1MF6eDu3rwML27S!eQT_Pp_E|qJUUZ~guG4NG#kj}LAXP8'
    'm20mL`V;1<k!kDLiIGz2Zd~C)?Mw+7xlwtrTX~pVVlV<;O3+#42|A19j0T!Iez+-|6rWRAz8@oEq?p{Bm{gFEk{U=g#k$yb>|PtM'
    'JEun-6nB-$e5Fj%T34mVAn-acfyq^f_kjSgkcguZ>%_)eU(C@bsPlXoxd<*L5jCb_WG1dprZo>siC6a|piaqwchtOZ(c-xu5U+m$'
    'hADFqf@L)w%JNLF@TtaIw4SWeBxRQ1FQnD`>}pu#SZmY2E|~84A&<rL^9X4v=_ZPlgDHtcC57CcAPKx<wA)l;^6^S8@D&RcFOw;B'
    'x2cZlrWN!_IkvH?EJi5gmrWHxjr6Ao!>_O~Jl%q~sr}@pTq~7+>sG=Evm}1L-f4k}=iDY;a;2E<G_tLOY@`b*g|M*0-x0R?0(?Z1'
    'IQ5PjM+dgF%!@k%bYrA6UAV>|6MsrN1i5gH>m$+<5n^Fqv1(4B0?IeSr>N^Z*;}2Pkfe6s8VHeSt~eN0+c>f5wd+fK!{?8}QeFNN'
    'zPWQvL3xMnO88PJ65>`w{7R7sYU`B?y?%TwB?_+5r{bew^tHKzo%%yw(3#@7v%6jKzYixE1?j7m2b!6WZQ|r5npzR_X^H|s*P7~N'
    '3oB}@#7Y=2Vpr?sZM1>!?%ta~Hb1wAp1XSm2ccw|$U3!nNUA7`z4X(n(|9BNY^0S*)!<nwXn1Hc>VSX=`aV5TpKfVMmr%*_c8aT1'
    '6}QjJIxJQx5i+hT)yh_r>^JILm4gF<RU{QxX)5uQW<xr1znH{q3#-vwSf4MHt0unQ!sMB3a9kuO%SQj4(vpzg-fb(gA*U!0gx1-u'
    ')Dv3?Ma%h&ciZ8eNlLyBPV!Q@Cmtf8Nq^;ogU5ItjCH8q%D({x!z}YZI1PmacSc2i(&*LDajVyt=os{-l<u=7NAmM=?2xQ~FgEV('
    'QNI@D{#U%7h2wIWQng;cPY(A<nM-Ts6}kL)8>(1!s$vPuGwICRzUFwOX2*-Ps1Le@zWP~CxvkE0%57OyUVoOFEosNx;%T*0Ej=;c'
    'YnXK5L26A1x&sNL?RrWFxL6h<Q5(?k-t%>yeJ1Sd_bScVE7tj?_XQ6j;+C0SdE!}tDasRuq@=_msmM)YeHfL_6ss7S!d&wC3ttCV'
    'mb9&e8AzhLsA{c0baYFe0bW#&H0$;14At~_x}Qk9>B%)Q$5}-(nKR#r(`CxiB~xWaGk(2mnEIc(wp>h0c96$Yo9|U>l}5Q)q37@p'
    '@ci^Nna#qDejK>u1yiVs-08V07L`1Tdp}o1Hj>0t;DAlvK|-yK1_S6oxi6C5m`DTU12OQ*t?P|K)jrwX9+CwzNQleEPc|qIG{`q*'
    'F44LTnbIC6FYx3z9<v0Er2x3?)gM&0F}jNp#~&HQzY{TxlOM6v5OlM>*T?L;b{=hg`VNQXb+j%yF|;7Zg601e2uok0i3_j!xdPll'
    'BSqe!@1Gcm5)Wrvqfaghu>lW)oNbJk(`yu^b17)WMCG67pG&9P`<bKll+L9Pv=5nI?qi>YH$pNWmw)>s{1m(UQ9i4{@4%4-7_E+b'
    'o7bf|VPBCm{bfrZEEkK4TU_}BXG*m1;C9*J8lexKJ%d4Deq-PDk4Y*Hcn>EL)U~@hj++(`mchc0z>%K&(C|9hxq5Y*F5J0X4oE+#'
    'kQp7<603W)6b_||Ss0`Ljuq6qAi!9PvCmg6b{zmF5B-vPt$)c9eef_pa}5-*w(H+|#KpU#Df5!n|N1OsOzP-HFvw+iP1HMmm_vB*'
    '15ES%{kuQLS_CbYWydZ-FvnLPpxhr{eNG+DKcE>7Z;^AoD+b_cdfjhYJflZWHDa7j3$G<ux530DD6jD=wj_m15n3Ar2PUHDvl4ya'
    'zUO{o2^)E<l>#_X$1WQB2V3PD>hhp>M%FN%!wODwDDiY`6H!FxZsrvr9o#G=okC)}qHzA232d6{ajY4*o036*=MdziPJg2b+(F0|'
    'OS2#8$C$dzbKH^mG`U?h?&LlHTbi&iqQK6!!Nfd1Xjb+>>X)}4t5D3|m?CuXrW~S};I&#(L@~Gt(NWy%J)u;M^42*p5<I(`cU!<a'
    '=8>kj2hBqbDXE0DiCG97eZaufdcf7ZaLwX!G2u3qb>Ic9t#nI!PNK>ymKslrU`DOVaDl-Tw_aS(&{Z)sys677IjWNsnF8h$cPsRs'
    'QRN3ly}bG-PuYrS)DN4~DEB%ufmtE6>JNh1)?s1{dP%|cz${X1#4Cla4+SL?ccIM)<aP+;ZoRQrZYDtxFP)a2s`+KzJF?ps%7Cpb'
    'Ft|Emdo|FIRJT-1P!n#f_TNvqwA%kUxVO4EREKPoMfew#LxIPL#e||rQDHPxtNg;THLC4N*G+SWb%Oos2kI7rEqM^0Wuw5v@`q|z'
    'k(eJlq3WA?L5{B2hu9SlLquZs>xvrVv2?RIDt=7E$0hO#ssiwaU$I;A?qHSec=9BDDkY#TM3j~2X;S^XXFFKN`&h%A;^3g?TmJ`8'
    'O9KQH000080JKDkT`H}$Yg!-x0K;(r04@Lk07-6iWpZ$AWq4mrMN?l!MK5!5V=r@bZ*pZXO>bmnY(sBuW@%?rbZ>HHE^2elU2Sh8'
    '*LD7`UvYO~m?X@dU8ns}P>}^n;_fn*D4C+XaW}&5h#ZNN9nLT_q;?gBfKvl0(4s(`6fM#=sB70q?Iv}A7A+v5?FViAKiFT=^KxHj'
    'hI(1sL3RO&oVhROo_p@O&pG$pqi{4%(up_~{WS0=ftZQIG#QE8Kb&S0KOWp(UJ6x-gJjg)Y3mZ6ch?_>clqh<Wnl`Al0guyC-Gr;'
    'R8oQ7_WA8NG#yN{pgElkcPB|2s2X?m6DYTI_paD#?S4z_ZErQi+V+<4BOrQkBKm%shCwFw;&39uSRhe%Bmajd%i>uOjKyRah%88t'
    'gH-sL@S)8l4JRieiAClg2i_8plTAdNq$58He;5q*p!XF~okDvxvGSJKoupxWMBl~gs;E?I9y}RU;a9RZ9tY{Vp9R$#)3`AmM`0hC'
    'xt_q#;vk-6Kw>O>DCq+U6EO%64}%n5&@iIlIEXS&bONL>3nO?D!Kj8wk_A9yKm+rZf)~UnCN}k-1C{M8o5H|>))?5D)de%QJB@;j'
    'C_h~ivch39jR#ON4xWoGe~i?sSK~A}h=LKe^LXDpe(p!lu<39D@2EBYD1P)KC|C0ileFdcht##|ONj80iCOiYJPG=7Hy9<y!2s)6'
    'Pn&T+$Y5UO+nPv&$uy0ZsRc=t4`W?XtjD^Z<|nphCSh6kYmNRf*56<CGT?mgWDEqZtcXgt`RK_zz4t0LNv!IOW_HDu0PYi6FMHrV'
    'Zn0D-o_XVGHmp8<?G*c)v0SnoW+E7kCnryJZJ6YMnxLuhhJIGXN;UEN>pVN&Q81B@ZUMF2ks?$q>=H)}5;p-p>FzU8eeE>Y=uF%d'
    'ubpD6vzno5#&mJnOqQ*4=Uiq+KT#T(CH-L-4M2M7^^AV%ml=KCKKOpnpLj4+xGwE!F;Y`~JdW!kg@^k!S9<W-f_Xz$-Llvh6Z39q'
    '&Sc3bsE)C@u?Gq)on()~3G*tRHJ;XLhMz@lLJ2VnvrO@k<Qm8oKJfN95RwR@`KiSlW&umEc<gx|F0ozYr0k*wi)seSfn{xYGDtx?'
    'bZG%!Z|zRU1E_(k_f$apRzWc{>$N}h<D=jYY!$~hS;JDb!N8!F95jf@{<0$*-@u}#q992mdZ1@PdV|4}DQpAq&~2blq<pc;$#A9X'
    'wbMfFnfSk-{7fxNYgNkMu%GNE)3gu!z@eC=uyvtg!40iHP4y0fgQ~;NiSR+LgX1unX0U_c<~9%+ao>{-T3l7)gf!KKO;m$<H+$9f'
    'FW17U>aDJ2bH*zHhSep}2?TC>Cj$1+EX+{GTi@-qIve63_2d3f90Z40=s^$%xM&0mJ+Q!!qU3on@UW>Kumjl;#Dj4X#-w|3`)?pS'
    'eBu)Bzfs~3#B(4Xv@j@07%(6l=<x`;8mK`DC=V<Pqe%D%8B|s1AZ2=Yk*BQ}lK`t?rz?OdPU5~^#l&<XvrauinYyH6$A{_T9T?R^'
    'tu6+^m>%8J3m&DBpS~sj_)lsu)oJpas<hHHNvjp?lM6)Q2qr0b(GLO~29J!%L>0!fFWHH6oOu<R9aL#m1$hP}SxmfC2}+D#eFaBh'
    '9Qa3pHCDp_YrCfAwqRP*(2vY|e%RbxBTa8ux$2?7u6iR<Qdo$`WvzK^Q1+|#h9dW#u7_!V8UYGJHl_igFj!p7JC+FK9j#Z-EJxL_'
    'KNw)c%Vu>pqv!rfMompXUO~*D71)hKgm6qG%mNOn0njv@z(`3piGY!R0uTGqbP$*plNf4};8I}{OdueGO&Qio479=zXCb1z<Kid0'
    ';W;`G#9<nt7WAL{AS_ZK?J=mmLpHS{tE_ska(&?YJz%?f>)@bfn))YRn9=X5RtjZI_hTe4RV!XCJY<1f=ge@?Nem^=VQ!=*fpz}W'
    '(buYw2Uz)t*2+DU#vDzqwo;pym#>WSbkEk^E^}8ze)uy>Eh06S_DUN_u~*X{&&&e#;<mOxyGZF&>f{aarj1TW;i8&st#<@&4lpqw'
    'FrX)4MTSWXn)C#=7C+8Hc+dc9wYHulmSX-+mc$z%69UvnnoJRH($}m%3`RaF;zt1~+H45(??Yb<8c-U@pu=qoiP(+?ShFq;rW27w'
    '1F(A94?5f3)`qK#vB^Hmj?c^N040JXHl5;T#qIV%BLPO^y`c(g83YQ9%<zEr3>aO4iV}Js)r>YrKJ0W586Er4G_dVFdf*y*%d%dW'
    'NwCu)O~g8k>aHb86!`JYQIl#K_s~tmnFbLahnciM9R*#A*-#K2>X<Yelu>j1SZ&(aVP3|#SJ<d)8ncf4XF-=()=LAT5bRI<$U13a'
    '3uX?xPPoE%cDFko=rpjC=_8|(@bE;nq&6ReTqB^ZJ;>}G(|x&v0Kfb-OYopQFq;<<y6UwzQ0?&K=F9UQBxK2T{mkLkgoYg(tSsrI'
    '%|UIH+)YicLrpA|QL+c6^j=!Cw#8f<q@VP7jNXV@oOUPvWSWT;X9&1MwmZA6Zm%L>q@C8IifD++*7ipGe!I0%$r~?fQLwza21FJF'
    'F|62yGXV?O@JudkoXk_pG>PR}(?gfVJHhh}+GZS3k$<`7XMutVZpUt;@W5>dA1tnni)15+0=BI3?AvH<wtB4!G()_q=HKt_Y&7vb'
    '=y$dBi6GYaG+wj|_}Q{tpt)Y5Bo6{UEbIXHH6>yQY>X&qq$VehjSa%|&}`lKpBmgvU64dIn87Swbtz3Y45Q*MFhi)f*Ll0M{isu^'
    '>kY91f}$F*HC_Wv6<8#efP(aOTU*=jg7BFd&<(1LhKuxw)_oEop)5V9&Rax9%$y!ufVTYD$BhiTkP^)3uAig>4-5@|a0fw^Cmx0b'
    'j{6E$;r5Og47L@3VZbe%7Ox@~g|I}Q7OvquSw2ey*I=_wedQv+wLnlCchM+;(y&(sV3MIF0d$2iZGvfldpCSXUE*;&J#@gLe==3{'
    '-c8am^oU#FAVfPVTLw@h28rlw_n;}9L}TGVo5TgrMfi`|okM;WMEW_`jA1-4SuIio@yHT~=VdM#H66-oCTM=khUPU~Y5)_afn(i='
    'mQJRctdZH6Fj~;)OcZ*(#>taaW1>P@LH62!N3}w~<Tv25)`aTfxzf3{WUV3Qq+CKS<xhuFvhGN)+|%-PwP+2MtsYy-^%~mV+z{Qp'
    '&6e0|@9wrc55)a0P_Vw&?Y25S(d)KamAbvK$hKd+UUsCjK*=vnINQApt)!ePX9LNr*dd9#!<LDXyKESa6<UM!G)`$DPRW~Q12nz7'
    '<of9vl$f#c4d@XtWB`05^agt^ImSmpdW2?fNT%;`pgkWMAX08?nn3|rLdh7BA7NY4AkzFrM?shhgLKH0dKN=}b?Q1w`p<AxCW&Wz'
    'F>urk^6c^6k3JKo8fH#@sw+9HThL@?`~424(CvM&0kh$be?ra(z)=~@EHp`{BAq0MolZe~0DGrhhTD#duudbRk9^jm-lC-OltV3c'
    '9--=oxrcI-;KigaXO*k%#{L*s4o|~u6P{B)@DXfO{T0iTEhlC`Gm)%zv|FZKTnJ`^*N?r44-+@p!V$8sOczq4R!XPf>;QXk<bz#}'
    'LWGtBV^CVL*m6Y+5|L6itP&5(b{ZaqC>mSlph{%2yz&6!zCm-u#LBK1WJ|u_c%?ceiy^BzY^$+1T7m;oS(=Xv2Ta}_1W?v~q$rWT'
    'Fcu-f=+t5XiwsZ_62{2N&w9cEJScyqJb-J-sEdnH!9b0CbHeC)jGa>(192UXk>ezyeV{WPftAL^815RKeT!d$VZG}g25p#f*iNgU'
    'vXPZg``cu;+dgMAc<Uqsm8sn-alo9u)R-k!g>YaM&oPDP6ekS^E{TV4HdLoQ#ilCX1nn$Ra8Sv%<X-$(>gftKR;gEP=n7vo8{xCP'
    't-#k!JVJ!u=-Afys`4mFpY;)Vr0{AZ$oh5*+v5tA+xJEw2G4LjkDu|RK7O{322wnYA~47-H!m;v+;EgXqae%cmWNvU9mp6|Cu5#t'
    'fY~<uiZmXsk7Mk!69>XrB4G~PzD7u6sOA$#q+Rk~xz^>^!|+8gVB90&gWLPs_IID))^7R_vq!LH^!;>zMjTpjOtsaLgiWds2~Jp|'
    '&1oV!AYd}t=yUZ2@2b0MD^X_xxxIyJkp*M+lvU{)spT8-tU}PB_094X%QKn`cJ>wL@E_?$yc1Mw9=^5@6xf<hj@kf{<m$6F8u*9?'
    'qqhkKHY87!wDLF_<y+s9Ik8dC8hRS3wT4*KPmc8^#T+}!I2B6En%Am=w5Ur<JJz<UAkF5|3i2ISU~#CI>8QHW)4-)^D$$~1$b^W`'
    'gAF0RFCB!9ygaA^me;U>At$B<XCc*XiD@_@=N>s2Q&65Wt(`PTqE@}uX#Aw(kH~s4Phi5p0wY^CCfHXoeh?d~K@AHVa7fCE43Vi;'
    'VW+4I5K?x`oig-Xxz0Z>`lctqvTus@?M|=R?zFnQH){gs2wiB(_;z+>_0ZCX4JjMBC9NK7IMWb^ev}3BnZYqsP%H_9UchjGO$MGA'
    '32Tsosq-^NY35Pcnlo>Koh_@Ks+3jOxNY1Bti~Ps)ajGH6$*n`6sQoxa1gYQVwlN+94PE*#3?{$sYAem&bXai!_<i8w>0v0n(J?a'
    'ZB`+!IkF6VlV=P|Jm<T;X0IjQ*_)qz+!31>zZAWPUw$FpZO_kt(h;wVy*4rkZFCx0wh3k?8;tP0I3#*3-3b?e)p;m7FaHc|#I5=H'
    '-?c^c-HRWK&H4G?v}+BqK0o_xBw|oDBKq>TQ*ji|&%Xe}=i;MS9L&#uK?kkk<%buai1^|&Fp`F$n9R>U!Jp^<DmK;>UF+7uRXoD6'
    '9Yx839|2#RQIOJ9!S*XZOIk-kmib4(u-mtJC38#@tH6vUnYxJw2gwWB1B0Yf*y0)jW<Ky>8RJPR8n9&2?!MjLsgNx+2+1ymI>q8('
    ';zijL78;zfZtH&gyA}PM=dtz9UUL&361vC96SI9%7Lu@FvTjX#6>C|tV~fOulw5J8I%~PGXiJyuVzxW$Q%X0Gvh65S44Kg+I<h&A'
    'Wt~ZKbQA>-ZRs*=B4efJ3g0aNSLQo3L+$u|)Ui=8I0_ypX>ga<O@+h^YS$48f<>9tuq!j{k+TP<a1}BH5Rx>!_4pi%M!879@b&Tm'
    'W}Rf;xVp6+75fJf`IK*|$`+L4l6Y9AupQ9K;P4I~iqKhL8j?V>OJp>iOzD^|c+rohS$G_H(pM!t6t3hDfb$$*fugoyqf<p4+WUqh'
    'lKi?0Sk<5u5Y;0qf>GX6@jqJ*$adbKRVSNdGHB+5=mv2?!frCA!dvyOE}rN5gszx46w;*|Z{FYX#8$J@e9-DP#Qj!p{h{d1&p!u+'
    'C?0Ol&;D~=w7NStYm@>9c!6)HYZ!bZ14=B(JeBTflx=InW-t3UtX4|EfQtl*o9*HaU%S>P>4_G_D42-BL6=<?P)MD#+hvTMNQ0rW'
    'd~)uF8+!@`tetcc#lmIXh!rIYO@N`Lzj*eUHoTAq=Cj}=tCkk3S-}T(^nlP~(bY`<GaYr=N52-Jomy^)2^e@_;Z$!kmgx__{H-tg'
    '7yl02NMMO=tkuP{i_a1<nxFrDD2B9S^S(_xGl(Coh1*sjnG@%60QlbG9Y=2?&v1?@GQ{PW4mMt+kZ7(>p&@);yS!vYWze{5g(*vk'
    'r7O%9n}f@_g4SWg3fJ-+w*YHek*g)6YFzWxv@|olV7Lwq8_!@c_yN7m6eTqbgVay^!xK^EcpTJbaX@ho7`x*}rC}JW-RMR_;Wq#z'
    'k9DXT=x(huIl8DM!c6%Zbz_&ug77rBK_F^FFPX_0T{k&q`QvePvTO5MhV2<GV`5;k1;L@#&^z<9|JeiJ`o7q@_&@>8b-=J--dy}#'
    '^t#)CKf%zs--chm`<I%y^Ok7t^|tTaZ*Oi2FzDXBcz;^}_G)ba7VZLSc6wlkoi)LaU5Da+Ek}|NmzB1hGv;5K;6X_Rka%aK+1+5&'
    '?*1#DLY5SAwoA9;I<o59ckbMwu?rk~p*p~ocY5zZ5BJI%M<u7>b^fKjdmB5z{g>YcE0tUkYn|AN%FIJ9t|=!;C843ZDeIfnOTGb?'
    '?pj_cu;;Kvhn*{Ec2{ejG0Rr%(*^RQu>u2}QY<QsMbU6}8Mh<tyyhNPbD=MK4O)fV;Ft2o(eZgdN%z{ieP~)9Es#^RA(d>tqKp<t'
    'H0cJ8S9OzhN9J>z9rxib6LadOj+pV>y4!ptk@9Ftp`oxn;DH!>)mft@smP}3F`mBhF@$F|D>Y0XvFc82M~ldT>Vq*yJnW5Djn<P6'
    '9TVy_j*I$-w1e)?M1AJhc)nFT__^#|y)^7#@%nHC+-O{aYc7AZL8x{&^@O0a_8VB0921Re<@{m1tt#i+s#kEAIocox7L5>DWi)z}'
    '!fw6F`GCv|3j=ETK2?XK>Y1kxODO`S;ViY8Fg_u>yCRTu=a-Fj=EB5sN9LW9E}vYVX^DTbfL1K0shsM1VR9vK&I^@YFz4jZMP<yT'
    'U9^DHuNp!LhPSZ7lD%UToqp=yWkxw09NH#-x{1D{i~nwjmp{GuM2v^?^H2K%e*QcZ{rTCaQ!%{wbvzXP-+d<iMnLv~p9S7iYXQv+'
    'Op%w7P8}6?U7hbP{K9b*o*(;%hvepVj($z3PVgekCYdK>!15uVv`&U$<{ks*Re(CJx7PDaZC1-yz|~n<0T-OrRs01V^EuZAZUWcH'
    '%nA<uX*Ai@Cr=ilk?*<*UB9sbk$khoF|Y3aM$XK<R<;;HXIo0MmB6*d_W<r=_#)IOBU&GpE$7LWT|I#k@N$+%Li!TkWtR`EPF1tb'
    '-QD+|Y&O?go2E;PAa{bGp*PV}vc1>a+3P*oYPLHZe+eI+v^((ZRY>b@KU~BPbp>iUhud;}=pOR(v(;RG*zPQzp~CR)Eg(b+)AB-L'
    '`WmOiYO{or-#@RH^2X8D#b39<1p4xe`T0M98PuDfeY7oYq=(xV?{`FxeqL!3Va<Q;q0jzf@$UTW*FDku@{6UL7(HTv)njq=QnM$='
    'hHuXLxl9${ih7gQ(IqC5rK-L*OUW%WyF&Nn>?Ezu^I`VRnlg7bF14AK><PcrY+7tLC<|tR(ZEi|JOs?+M)mk|*i&+%bE%)v#Uw=}'
    'a@py?%;K3m+Ai_2DGysfnBX=CwM8<X3*B0c+W<~=Lj{kk?AL<9!Kx>zAhiAV@Zvw9sR@9f55zP05-M2KzxbGLeOd9vbnslixfA-2'
    'Jh9pQ)Az*Yc5{RMQ|53F6bvZ~^10M*)^sEty$}89K)a!b@MTB(=~0Bc!C~&gcJbN?mT`liY|nn)qs-p>T+HEP)9*e5Pj=cD-N*W-'
    '+a+#I(^$^6N#1vTohOyf&ByolRWZxIX_tNdb>Uw7vR-=DWw_G?AW^#Sav^nv#jzMi0<v{no`p-{maPw}1`my*6MYBIk580;)43<A'
    '9GoiHa6CPT00W04(g1_A>4Az_zmCVUj48P&)~g(tIq$-Nj2SRlTX=66gW8}opL|1>C$s#z6bCHlaB=aLD;2x^nycl1Q1gI}gFJY$'
    '-{JXTes*(v&#I^vicnR$3Q_b^mboRJeHd+j$FFGIh_IA$y*IAtgV|CJm2hj;IT~D`n<EL6J}e~3*#WK33uj%<Rf*ft-ar>uFI}_+'
    'r+FA>u<5Lu3!w{q<`k}oR#u2M+A{q5wlvK6qzIn8@kXu0iA9AThx?Y$A!{wARY2vsigi!5Y&6Tcdh*B^_33pSzHS$w^juyP%V@P<'
    '=)&$m7NOnL0Xij0j&&nOBZHQ6^yR+g>dcX)>)iktnM!rNatpvHhlA`ouj&HAaj}oXc~N)VlhQr3|0*a4aKYb(eCr&6O9{eRh-aQU'
    'c!nc@FrK$ROvG!aMnGri(NU-d9VZm7aB6k(6*hkvu4Q)rSH(^17e8JX4=>)|f=@r|0A4!#s4X6}=jZ<>IuG{VyZDQaSffa+_22!='
    'D;(lCqiC1)Hwr?g5tOAUinwLKhog(mvY|~5{i^1stPmAu4rOsB#C3(^z8^+(=Y_{0;Q$eml}JiSFj@(m9nb|wiy4c98f=b~GJ)Ho'
    'F7v0;ND|+mk+GOX^7yrvd#;f|7{O|;j<EK~lh;uw<Xh2cWbSHK^0iJ7SLCR}J9b6}c{Tz4UD|PVAPjE6-&7<FwrxURggl-`n?9zc'
    'sEJT}{^Fo0eJMxX5y@v8x(bRpr#a50XLDIZMfutuUez&QqR6H8;k-VY>70}%4-S;D(%a14P@MZI(>VOWG?4p_I?2-gOUY5Udusd3'
    'Uq?jNf|*kjqBapXSI^>9Sv&+g&jq?A`6-w<LLUQ{Mr+--ahnm2N%~C*r~?$CA6r<Nq%}Z}lM{=YA52cZDQXl-g)VGDaN&@J)6BAy'
    '2Wc`LTjY#nA|{y=!h~%(T574}$jEZhAxWgP9HRB>JoWjaW&}))LGXp_ISAX;`KF87jmK1?3_C$Vu^qg>e#=dpa(T8DqeB__*q#T?'
    'O`WO2)|sF|M$?GI6IY-L{(R!26<*6Ls>^Or=56b1+tmp1NfE3kQ?fkoN#H8On2_NzO-9jBxay<^8^@<xK7o0J^)5;__oXPgneAyU'
    'q@&b`)38W)&1u%kjNwxmO>IX}6SJ_24e1Lt!;Hx0*f&|zqYPho<S-~d!pAqB9gxj;uC|)JC%yM}T2i{G6lZ3^j0ondx`k9*U{x6E'
    'ptuanQ&qEZ6i%v@I+*u(3+@;RJTA@csj&i=sa@g(mSkXWd|ePe6-QniyH??y?cNiPJ+GC-D=pxeOj@zi?Dn==9XvRbbg<uf1MgE$'
    'M#i5(Oa{u9Z`8q~?e5#_(0r?#@4#F({7N0jNPOM+EfjP+m*cTa<8jH+3wQ9?MD<s8_wK7tbfQw(_hjC!tVl?$jOz<0OWxwyH6#<o'
    'y7@ACFKO<QdA|wUuEVt}nv^_qn}mJu)f;5iI}OsCQX!e;=Xl`}-h%Erds}NHrbSlD6he6N@-D7TL5Ydl@dSre7jNEsl^K(xqQzhi'
    'N>wK}Xt24q{cfwY!M7GRcVq5o?OMhkyXS(#uVl7nH|*R|Q>R~z)s|xWny7Ph+*hQ|(u&ulZt*5IE1VGKe9>z6<*;_O{Vs}97de<w'
    'bO~acj0EHY#;a8|<JHa`G+XzXO&~z21JI#exf&%UH49q3@y7DfB}c0YXf236)ouydnJ!*t^VxT{)Ul*Of~p}oHHN-rjY>&@IPLZl'
    'bvfxqpw!9Y;b!o-Zhj66(td?}6$?_2;u#RduFFGHPdq}O4W&tjr-3~D(FaMMlheoKzbGV$q)h0T=E7vYz=XNFicXHJkfzLhZYM&o'
    'F6OJl5G=beZ^2Uxgxv#bthiTp=`_9<zji8Xe?JN1YUO)zrIsTs)yBif594+`o=)V+H&CjSX~uptr(SS`c^1=P(Dk3^Gp$L4dA-mo'
    'PIe=&zvbe!QguHc$l3z>oY%SNyY%wA{3uShZ!7am-D(5Kz~|5n(HmZTj!7T=k;vxfAG!e#FF!<w@<BL1``-zC!HcN#^M6DS^RMvg'
    '#l=U7=+Do8<)gQG$&RD;!J5c|>&C`iWo=y}Yhv;Ck-6GarUqS=b&E@y2J=zp&;%?>5*V_3DXT#tgl1_$qz$)zStbctq9m7ud{ex@'
    '=N!ZsnalNJc?)V%R*b~6e@+h0+P88MXqTmVcNPQ%cjuDHxZ9aq9MiRx=AN-d+g^}X?mS6#J|*^|JmTmn8a=@a#wLqRE+qVVqqn04'
    'Yh^1{5_Vl~mWaVs5t*=nAHV$R#RnK`_Uj$dd5F<w`wj7cvbXYbp3cvI(HE18-^4?6hxJ%4*iZXHDIQ+o@bm1m6Y&CSeFy?J!ho1b'
    '`sHuu=f8xnJ83eQ62d4<j?rJa=rwzWmdawtBs2IcX{md+-9T?U46L|5phh7mx)>HF>$#6vCoYu+i_Ml6V;N2WSqQS!PBaIE-!e(E'
    ';k~4zm>D}44lNbu4WiIyMI7a{l-q3YIY_DyyPjH5N_z4ryc$z4(AnnVBO<ALWjdh(z>zOJeFb4v-7{Eq(lue8CMRVoExM}{>RFsD'
    '<~ZU=alQ=G5JQt-(#ohOFLBF1Ex{>^t=veQR8OWh8_3k410AH0(FJjN5kaR`m+?87e~cik;{2(O%Mg-cRvszI$6pOGg)w2KYvH7^'
    '&Vg4<jHjrq3+KSEG^Kg&w2*}g*vdkseaW&rI}w;lbe>K7{UFPV<5C6e_&%9^4d;z}kl0X90sFIaSw*U@1;GuQm4K&{SDllV-Go?x'
    '(IsJ|64KxY(-33hoV0Pvg8sY{YCAlnMN~fsGrFy+2cm41%hC+G2FhiTZNFdRC6{b(ktIWyJf;|_z!!}?u>;jJ`YQ@abR6i&P&(k%'
    'L2<~k9Gm_C%@NqkVXG9?brge<KjsWoGSf?ZG(EZa92f;foSb}X$%qpK=5ktKmfQZMjqkHpJJ^uP_qc=NJ>Erc)FB5^f2ljbq48>;'
    '03W2<Rq}p;CHJ_cke*JIB?)l<$`QP=x#0YP8{39}a{KllIB@gB-LkXOVU|suov!?EVdN6iVdJ^0&$--mzpwmsPL4V`-$dQ&s-00+'
    'CLb(Dz|Wi`d~+CggCur^G<KAQyO5%ed2aFaRdU>E&?jS!F)YgDetq?PYT_GDs0PYobAI;e3E=$CW6shyOy+0*)dvLsiHL_6AIIW2'
    '#CL4Fzx?p!2WYns=V!ke0}Ps<|2Zb4IQyrtG(+3MWPgRsZC8|Bl+n!+5GSdI;{I@c{>fNGK&I$}MRWEUrM>z~aWp^wO^9~@?75P2'
    'S&BD!TohS^e;`BSjgtD;K?ceRJ6oa?cl9^_<gJ#n#B|I54^T@10u%!j000080JKDkUEJ^1Relrz0OeEw06PEx00000000000Du7i'
    '0000<ZggdGaBO9GUrj|*UqVGMVQ_FSVQ^_Lb}=tyZe(z8X>N3LFJxhJXku?+a%6LKa%Ev{X>MmOaCuNm0Rj{Q6aWAK2mrK1id`n~'
    'VS3#b004+g001=r0000000000004ji*AxH%Np5sya&T;AcwbFLQ(r<wFJW+SFJW+LFLp66Wo~3}Z)t9Hb1!XgWMyn)Z*FF3XLBxa'
    'c~DCM0u%!j000080JKDkUCGY`^AH070Kf+T04)Fj00000000000Du7pEC2vWZggdGaBO9GUrj|*UqVGMVQ_FSb7gXNX=7z`FJ)tH'
    'Uw3bEYi4Y3cP?;wP)h*<6ay3h000O8v_y(sh%mFT*#Q6mf&~BoDgXcg0000000000fB|AJ002pDbY*gIY-M;~O+`~*Mnx}ka$_%H'
    'aA_}XZ)9a`V{dL|X=g!jX)bDWP)h*<6ay3h000O8v_y(s?(7hi0Sf>Cq#ghOH2?qr0000000000fB}Os002pDbY*gIY-M;~O+`~*'
    'Mnx}ka$_%JZ*6dIZe?zCb1!6Jb7*33VRB?IMMF+QVRB?HYIAr{O928D0~7!N00;oIM2cP915^)EDgXfgr~m*c00000000000001h'
    '0oObL07-6iWpZ$AWq4mrMN?l!MK5!5V=r)FXJvCQLT_zDZ*FF3XD(`Ucu-3L0u%!j000080JKDkT`H}$Yg!-x0K;(r04@Lk00000'
    '000000Du8+X8-_6ZggdGaBO9GUrj|*Uq(eQb8=%Zb98TVWiL%{WMynaZ*FF3XH#@<a%C=Rb5KhK1^@s600#gE0F(j%02PP;0000'
)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def locations() -> tuple[Path,Path,Path]:
    be = Path.cwd().resolve()
    if be.name != 'Interplex_MES_BE':
        raise RuntimeError(f'Run from Interplex_MES_BE CWD, currently: {be}')
    root = be.parent
    fe = root / 'Interplex_MES_FE'
    if not fe.is_dir() or not be.is_dir():
        raise RuntimeError('Required sibling FE + BE repos were not found')
    return root,fe,be


def safe_target(root: Path, rel: str) -> Path:
    p = root / rel
    if rel not in BASELINES or rel not in TARGETS:
        raise RuntimeError('Unlisted target: ' + rel)
    if not p.resolve().is_relative_to(root.resolve()):
        raise RuntimeError('Unsafe target path: ' + rel)
    for parent in (p, *p.parents):
        if parent == root.parent: break
        if parent.is_symlink():
            raise RuntimeError('Symlinked file/directory blocked: ' + str(parent))
    return p


def unpack_payload() -> dict[str,bytes]:
    raw = base64.b85decode(''.join(PAYLOAD_B85).encode('ascii'))
    out = {}
    with zipfile.ZipFile(BytesIO(raw)) as z:
        for item in z.namelist():
            if item not in TARGETS:
                raise RuntimeError('Unexpected payload file: '+item)
            contents = z.read(item)
            if sha(contents) != TARGETS[item]:
                raise RuntimeError('Payload integrity mismatch: ' + item)
            out[item] = contents
    if set(out)!=set(TARGETS):
        raise RuntimeError('Incomplete embedded payload')
    return out


def status(root: Path) -> dict[str,str]:
    results = {}
    for rel, base_hash in BASELINES.items():
        p = safe_target(root, rel)
        actual = sha(p.read_bytes()) if p.is_file() else None
        if actual == TARGETS[rel]: state = 'ALREADY_UPDATED'
        elif actual is None and base_hash is None: state = 'NEW_FILE_ABSENT'
        elif actual == base_hash: state = 'BASELINE_MATCH'
        elif actual is None: state = 'MISSING_BASELINE_FILE'
        else: state = 'SOURCE_DRIFT_OR_UNKNOWN'
        results[rel] = state
    return results


def scan(root: Path) -> dict[str,str]:
    states = status(root)
    print(f'[BOM CHANGE UPDATER] v{VERSION}  |  SOURCE-ONLY  |  STAGING FIRST')
    print('[POLICY] no schema modifications, all files hash-gated')
    for rel,state in states.items(): print(f'  [{state:26}] {rel}')
    count = {name: list(states.values()).count(name) for name in set(states.values())}
    print('[SUMMARY]',count)
    if any(v in ('SOURCE_DRIFT_OR_UNKNOWN','MISSING_BASELINE_FILE') for v in states.values()):
        print('[BLOCKED] Source differs from archived snapshot. Do NOT apply; collect fresh source and rebase patch.')
    return states


def atomically_write(path: Path, body: bytes) -> None:
    path.parent.mkdir(parents=True,exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix='.bomchange-write-',dir=str(path.parent))
    try:
        with os.fdopen(fd,'wb') as file:
            file.write(body)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temp,path)
    finally:
        if os.path.exists(temp): os.unlink(temp)


def apply(root: Path, fe: Path) -> None:
    states=scan(root)
    if all(v=='ALREADY_UPDATED' for v in states.values()):
        print('[NOOP] already installed and verified')
        return
    allowed = {'BASELINE_MATCH','NEW_FILE_ABSENT'}
    if any(v not in allowed for v in states.values()):
        raise RuntimeError('ABORT: all reviewed source files must match baseline, and none be partially installed')
    data=unpack_payload()
    dest_backup=fe/'.ipth_updater_backups'/('BOMChangeReview_'+datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f'))
    dest_backup.mkdir(parents=True,exist_ok=False)
    existed={}
    for rel in sorted(data):
        target=safe_target(root,rel)
        if target.exists():
            backup=dest_backup/rel
            backup.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(target,backup)
            existed[rel]=True
        else:
            existed[rel]=False
    (dest_backup/'manifest.json').write_text(json.dumps({'version':VERSION,'baseline':BASELINES,'updated':TARGETS,'existed':existed},indent=2),encoding='utf-8')
    written=[]
    try:
        for rel,body in data.items():
            atomically_write(safe_target(root,rel),body)
            written.append(rel)
        if any(v!='ALREADY_UPDATED' for v in status(root).values()):
            raise RuntimeError('Post-write verification failed')
    except Exception:
        for rel in reversed(written):
            target=safe_target(root,rel)
            if existed[rel]: atomically_write(target,(dest_backup/rel).read_bytes())
            elif target.exists():target.unlink()
        print('[ROLLBACK] Restored original source from backup after failure')
        raise
    print('[APPLIED] All reviewed files installed. Backup:',dest_backup)
    print('[WARNING] Manual SQL Server staging integration tests still REQUIRED before production use')


def main() -> int:
    cli=argparse.ArgumentParser(description=__doc__)
    ops=cli.add_mutually_exclusive_group(required=True)
    ops.add_argument('--scan',action='store_true')
    ops.add_argument('--apply',action='store_true')
    ops.add_argument('--verify',action='store_true')
    cli.add_argument('--accept-reviewed-candidate',action='store_true',help='Explicitly acknowledge this is a staging candidate, not production certified')
    args=cli.parse_args()
    try:
        root,fe,be=locations()
        if args.scan:
            st=scan(root)
            return 0 if set(st.values()).issubset({'BASELINE_MATCH','NEW_FILE_ABSENT','ALREADY_UPDATED'}) else 2
        if args.verify:
            st=scan(root)
            if all(v=='ALREADY_UPDATED' for v in st.values()):
                print('[VERIFY] PASS: all target SHA256 hashes match')
                return 0
            print('[VERIFY] FAIL: not fully applied')
            return 3
        if not args.accept_reviewed_candidate:
            raise RuntimeError('For staging application add --accept-reviewed-candidate (read README before executing)')
        apply(root,fe)
        return 0
    except Exception as err:
        print('[ERROR]',err,file=sys.stderr)
        return 4

if __name__=='__main__':
    raise SystemExit(main())
