#!/usr/bin/env python3
"""IPTH MES BOM Sync & ECN Review updater v0.3; SOURCE ONLY, STAGING FIRST.

Place in Interplex_MES_FE. Execute from Interplex_MES_BE:
  python ../Interplex_MES_FE/IPTH_MES_BOMSync_Review_Updater_v0_3.py --scan
  python ../Interplex_MES_FE/IPTH_MES_BOMSync_Review_Updater_v0_3.py --apply --accept-reviewed-candidate
  python ../Interplex_MES_FE/IPTH_MES_BOMSync_Review_Updater_v0_3.py --verify

No DB connection. No SQL schema changes. Does not edit log_cleaner.py.
"""
from __future__ import annotations
import argparse, base64, hashlib, json, os, shutil, sys, tempfile, zipfile
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from collections import Counter
VERSION = '0.3.0-MANUAL-SYNC-STAGING'
BASELINES = {'Interplex_MES_BE/app/api/v1/endpoints/dashboardstreaming.py': 'cf910fedc29edf8f1a424a65da058d1b5ec0b06394bc73b195431eb30ef83c37', 'Interplex_MES_BE/app/api/v1/endpoints/modelconfigs.py': '552251f87651ea6142f9fed82adee65e3357cd0b5e9d00cb68b6e3d1b0cb8dec', 'Interplex_MES_BE/app/services/ecn_workflow.py': None, 'Interplex_MES_FE/src/api/modelconfigApi.js': 'a37b62c058e613d616c9a65c3577a125f4f61a404678c447431cc39a50faa945', 'Interplex_MES_FE/src/components/dashboard/ECNCard.jsx': 'a683d3d35095785bba3fb57cedc801e7bb02163d611052ce6b96076a48f36c05', 'Interplex_MES_FE/src/pages/BomConfig.jsx': '7be37f4b193fcbae8f4ba4926a9050b49f620c19e5f5ec2ba5e2e5d0dd1b46ac', 'Interplex_MES_FE/src/store/ModelConfigStore.js': 'd8976fe0d3bda2e724a9852aa912097a6ae4fe62cf3350ca8d292a59112246b3'}
V02_HASHES = {'Interplex_MES_BE/app/api/v1/endpoints/dashboardstreaming.py': 'afe29e6aadcd9c1e7027fbec2e64b79c297bc01c55dec1be57563984b9a0e6b5', 'Interplex_MES_BE/app/api/v1/endpoints/modelconfigs.py': 'b3c92aafc5fd9bffb825630be5528517c9517df07f7384585f169373d5e375e4', 'Interplex_MES_BE/app/services/ecn_workflow.py': 'e3de31c0793c7960cac3388bae68c0afe1b76994ff9d2ab1d4653050443fbbde', 'Interplex_MES_FE/src/api/modelconfigApi.js': '9c6d6180a4fb0a8ec11385859f11ed23a40c1ab54080ad4d54263f5c80375384', 'Interplex_MES_FE/src/components/dashboard/ECNCard.jsx': 'a9dfc905eb6a7622731eda7505abf5c693b0ce6c3ccbb492d4243e0682ff7060', 'Interplex_MES_FE/src/pages/BomConfig.jsx': 'cc82f229b794e856979ea4954f8981fea4338cc290fe2d13e4e01e35307ca273', 'Interplex_MES_FE/src/store/ModelConfigStore.js': 'b37ea6bf0391a73c1177bffacccf0db771f47b75de80be951f61c0f3a5a81d1d'}
TARGETS = {'Interplex_MES_BE/app/api/v1/endpoints/dashboardstreaming.py': 'afe29e6aadcd9c1e7027fbec2e64b79c297bc01c55dec1be57563984b9a0e6b5', 'Interplex_MES_BE/app/api/v1/endpoints/modelconfigs.py': '004c11f32a1e4cb1dee3ce79d7ded90401811527e6e6f3375aacb7aa114f3e89', 'Interplex_MES_BE/app/services/ecn_workflow.py': 'e3de31c0793c7960cac3388bae68c0afe1b76994ff9d2ab1d4653050443fbbde', 'Interplex_MES_FE/src/api/modelconfigApi.js': '80d73ff7bf9d598a53552847aff490a4461a34fc44491c67152dc583b00c2399', 'Interplex_MES_FE/src/components/dashboard/ECNCard.jsx': 'a9dfc905eb6a7622731eda7505abf5c693b0ce6c3ccbb492d4243e0682ff7060', 'Interplex_MES_FE/src/pages/BomConfig.jsx': '0df501256bab731813a9e3ff5f1b3bf6ded35851a060afea864193fe07841590', 'Interplex_MES_FE/src/store/ModelConfigStore.js': 'bd5d507fcb68a5ae134cac62c3c7ade0f72c523bef283bfc06d940a240a473c0'}
PAYLOAD_B85 = (
    'P)h>@6aWAK2moM7ie23A)>VEK008Aw0027x002pDbY*gIY-M;~O+`~*LPalOaBweSaA_}gF)w9qWN>e3Zgg`mWMOk?VsBw`WOH<KWnpb;Zf7oVdF?z~Z'
    'yH&e@BE50L=lC8D^7azLWb2~ATbjRZout{JO~xV!PK~@qN@r!$g;Gpc^;`}TdUPRjFfElHqx}V_ad!iYj+>$o&Ui<+3!2&)cs;`ob-&;Ja8$_`OZ1t{Z'
    '^&T=BDKk#a<e!X67{h^H;WM<R+FmBNN4Tl(|O4AJxNV*IYQ%Dv>VzazSmUMCx=-jj_$g+h6L6u1@J}=}vLz8yGawjPYEtlvxO@Y*Bk|8aB1v(LKka%1k'
    'p(yW$@{UYXD3@koY&wq_dMVE(gZs*0ZD1Lw=JVmO-W4%t&|dSH&J?!%ekPg~aMsiH3B8SI2w#~s}~b?4Og4#dTldFs!z@mPwTG~?K`&N|kZTJc?nSF0='
    'bbYv>l_yD%9oYMG`;*a>UX;Z~dcjXeP=~S`2tBgod+Q_Cgiy)B?ahCG{E#On9ZDj_a6*ageYMpB;wPmUr!wWe3L^m(oS;}NWRfmp;V@(CZH;r>e*TxOi'
    '=sAj$aIRzX3ml+0unG4NJ~t@F7>?|rHD@vIBNd+$rD85OrW0~Xo#A*S70WpSuki@R1o;Do;dRGa@&Wi-YE&P?P<COW8H%n4{sn$hb<?J}zyng*_yvQX$'
    'mH{*_4VJkNo(~xQfoCE?LMh>+U-WI-|Vz|+rd*!!{8{rFo&wHQNyv}bT)OQBHwCY$cz&{HZCv(sh06Ke4A*e(GgqY;HgY%tFLOLb+o?u>-J01?;gD-U#'
    'zeHp$*(lYWwT!x35Y2<@)-c4oL0){$)GxOkWX3cHJB)I$~yS>N>Imr{Kj@(<$j&3+hu;n-IfvND@B%LHJTG6wOnLvaM4(mp&_oh5!&pGZr+!F3B7h<2t'
    's0>S*T_)<^sTqk)uKODUvyit<F$k-tM%Wt5_YEo;V5I@v9eCxc>92ELWTy8~5gv-2VRlbCwqT4{LB1&>M>W>H)kFJ^OKhly#C3zKL@V5fu73J=IZqxY0'
    '_k4f+7;Go)lT_&bM$w+ZPuEzwl_?SV_VKy1Nx{IjrW)sOUN&C^0q8tJFLecbvMTui_0OlOEf}-OxGwLX?S%u6NwnN&TKCvBh4g|GkFyOdDdc6i&%<(*S'
    '7%q_A$48hBiNtYVz#ZC{Ay6|M=~w3Hq;T9R3^;b+C!)s(JV=CLFJ?2v(kOztyh<FxXg{<rU<BGqsZb~+j>A{4(E=4hEcv)og7@z6un!treC4cxKWZjwZ'
    's73Gon<K%n0VDX)mEcdYe+yyNt2t#eBr>nVu|b)Nwr7Z3mX7BYWD%c9`Zo5?oVbHYUaXlQbD}vb`C%gOc}Up*rjMxer}FzVx`V#HD2_|&pXX_WExu$Y#'
    '8aZiH2xt)&a8?|CS2vc)!tYFuW3gSmvZp9sRP~IXWbJueTyZA~Ya&QTCi8Tk^h21-^$uiO@H5FoWO|RZyK3i-~|9kXN9kNbmC&C?V?{Y$O9i(ORmAdNP'
    '9dF^J}c=1hsMSl~j0g)<^H?hCmcyfrY#!0(n~oKguCk4_DV?+_T}+3s$!oQf?3V4;IxpsJ&9s0wyla@oE_F5RP+g~*+-<;r}~M+kjz1quqh20(%>Wh@m'
    'EIVQHSun^k;vVnP#dd8SUr!T{V)mujf*Fy@ch+^tgP)0CYvzaAogUZZ441komQj;!klRr`rYzT<7;MDG~L209zoNN8L;`fHLT`d9g8QKAccWFQXy}QND'
    '00l)R04#KQD}WId6y0FppN+s?#c505sC4d-2K&JHL;=NhF{GAdTICdJ?N8BIf~yM}N7uljS>O$8hE0@nFoMbmoELgd4e(>&4a^^RmyvN6hBqWxVCNPda'
    '8ft{(1*+^8ZgTWvag#8DiQ|JW#2NnbT@ldDBg#7FgZXDVoNL=2)cmchx#itOL(jB*Cda|9rl8;r;KihE%|E|uYPI#(#Yqco8sQv5Om3c;_eWWQj&j{pf'
    'k9W7la@KJ4j+nJ|dE+8<ARp@qBB2^S2uD&<>}eS9u>&EX0U}8MnBfaj(~P_V3{OM&g7|?Ei|@Q@mdhyk<DIGy9Y|W|81G>etQ^+}auPiM#$F0(^-AlFf'
    '~{^c~qTg7eLJQf%x4c+yQ8d>qEyGBo^5CiQCL035VNtxa~wFV;7IV3D%a-*1q^Zl~7h^*Y_+U1LHFaOak(!kJBLI9BM)G+g1x=ktASef_@%Fy-nG#*{d'
    '#Z}Ht+y)()Lko9*OF;4&Z-TLM|09*Y#D9b%?P0v?v!BJoR-XScTRAVu+4KUU>|E3ZLA<kid0<kTukSc~-3CRQU{nx8slNZfjl*yiAlKFIf^Ut``w+0!('
    'Mv1z52Wwln+26rF;qUiz(mran!1V;G!=(bakGS>O`uaWmbg!Na!XbvGTnyDIx^_Y$T_=qNB<_I{0uhKvoAnZD)&WN)Qez;vBizx)br7KvY10e*LUM^Nf'
    'Ag@vKZMCcK6m&z6P;YLd)~AUIaMjj=q^bxK-G4gNL7)7Vx+Q3v&WD^I$aX^rveB{z6=-&D;_`sMA{Py&H~p;ap7kt;7+oK&bWx{<|+8Num&F?GZe;yQu'
    'NOq7&si6Gk-8cbS{@1Lh_NRB*Ry|QEOEJlRxV-_$)gLiqg^`gl^aNt6k|c2>L2Sx-9|?%?wkr)$H|Mg5h=nT$!IE5oqywE@K_RS;6Ii&%hT1&)INF<fH'
    '{&lAauU$G4SB5B)+1sw5%^d5fRur`bp9bnA^ShKGD~9ir>_A(5eC7XjkXqV_^}!gA;l7^0;-UpZe6Gs#stcXDM?g^jct{RVoP<~gQ$Ax!2w<hkFe2ngX'
    'ynf)>??G!CT0x;b)&lYn4<t!`%#PMW6AVwuNs64~bmjwL2Gq~(b6^AK#uupSWcI5<kU8<TGwBoWLgXrjEuvW1BypOj@ZeE3g!DSQRfhRo&kp?f<I@iw8'
    '<)w-RX4L{WXbfjJCk&Jg5psz1@x2MpDL@%KsE|ir<AJ3j1&-iCvS*x{XTq1Mqe@`j23mSs5(~Je1pQLDOmokLHz0kX=nKlc?GnK~v9HD37EMV@vET%vT'
    '*s1N9E))aK};2jY*U4z3`4ZJl)N>-9s`6p^T05fh4~vr!HNM~<Cs>GWy(sG-IEg8Qki5bl`=y`K#ial$pn+2Nm9pSDhZP*xCjKf_)#JSZCuDy6lu^xn&'
    '>1_3X(E69Xxe~Z6kBIM~F&@*SyOyM#~1rXjwtu7eJi|UK?agDh|ja?x}mMmY_dlY9KAJ$4Hwn$9XJ+&V?_|<C&s^hcE-3Hq~$e4Lm<r8_$#_2$`nqDe!'
    'nbjqs|>!eVtY`#CWvs!LDbDhtQlQPeZTynr|#-4N%N<N#>p0XZ^Qrh(<#ZBysUAFFQ)EQwAH^G+(4+-bQIo?hiL%up$6$qNzFyc_PY_$WQujmzNNbl`*'
    '<2D`3v#_Lhhfk_ne*O7xvS&l)KmGM|g8SS!N@s<@lhP@rUH#8mg19HS`8Qg{*biQaj?l#)hg9cF;kuakwcmoYN>T-xs0VYt>Ofs<@1NcOpQuPeYAzD9m'
    'VX+BZxm=hFfHBi-u_SN`FhC&OkvA`$%q@DZnG5@FHtjC<EU;pNK|@xauxc;3=Mg&wN;05plA!~3hjT-iLw6~rrx?^tO(6%9ZtD{HhEGaRNrHSs8(bT8I'
    '@D3qVF2Ls8B=}`U_ZHCS^`P>fIvPe56WqWNnHM?WEV`2MU}I(X|Rac7kErbFv^*^bC|t>C`X5-%UJ~WZ9*Ixb34>T9PLzqAPEB6w-nIn;34=<E6OF8YP'
    '$?_Z-99MBeGv@?YZG5n2#j)muqmvATJu-zGpmO?o2V3gzdv7$_RY!L`wm_HXNNbT3iC(BXht9rhlXA7>lb$T;R?%TXR^Lj@sG<S4?EP;TWWS>Q|SZJ}a'
    'g&9ok?QS~{boGoWo+n28IVk6+2yqDVW6jGVRHqE1@}H?i5qJW0RXJdnEVJ;;|uRwO-S&=1?WdvHFv<LR*|t7gLP!9t+lDLh?LNl*#5lp`6CO{<X;tThe'
    '==cbx$mjTSl1O~*)ixFCZbNe*2&Ztfo#+gS^Z{7(9Ulyx8LMVgGV&yzisti&eJ#3DOGG8#{PG=YM&RG<|Oo;5#d=twN;C}>xu@ruyEWk#EsFiOmhJ}d2'
    'v>8B2wN*#~0lJ6|GW-kyD3ZTKOzvh>Nfiy0S$6?cm~q<;erLeH<nA^I6gVs(vZm-5VJ;_eUCtEWGNznGku<!;#Hr#?Tg(V(i_qw}66e(hR?n;Om?FB-#'
    'MDfGzxo>9*4O_-UhS`MzHXBK>No9u((kOkYLn){VYSw8)Q1Nhh#7j=Ek*X$*Wa~YlJCFntgqj;NqhBIuj7Q^c*ep5Tbgy`CHqG}Z-49Mj5Za|3Fm1>q3'
    '4*B*zRyW6-tnEb>#k!%E(_QpQ38=fgu~}8_~0to;u_E#_U-DcsX$B+oR$Kq&8hF*EhfBbscb$S8t6eL8O)eE<0ltV7^dvjJ)}UJ@>*@?v~bw&=E3xpah'
    'zppjRSr>?#t}@oeG5P&Nrl@|v3z1KiiqVZ90w?S?sh-&XeH3HY*0u&N)^@`i*|+vQt7u0a3@*C82-@uQUsf>~aV>ug|#KtVBy2rxL$cMW5O3QP!)bo9T'
    'sPeDE)Rf8-HT{AE_>*iT8BT7`oVEGNqiB71SQBd8k3wa~v$a0CYm}5KMz@RaiF?Roa7{krh@tqVhh#k+`h|EzqH&X^WdU739!kBnJr^a)1{TJXiVDw5a'
    ';N#1M1`$D0{0(a3Pf8nbiigX8Pm)>S>7So&h|7DleKoV7h;@2%Hq)G7*=Oqp0W8uSx;1lBXEpO^n}Ar&GIf2VsAtml4FsXoLsB=vv+cVH{vy&%aJawvs'
    '!w{WZ@@poo?zBgu-ENW>$PgH-?)2QfoQtH?gHkms;pflwXxv)->$EJzhs-j#sJt#R%bx0K_}3q|B0J(LQ(GK#ect^lGO)Lib}|*>kCMb<xZc=^JX)CQi'
    '-=t#LBp-K4_|gnbhC})MpJ&gItQcnC2%2=F7?)@61YR9L+QGf!1LOIY!Flag4rV9H({iIFA9u*jSn@mSbav1~8Zg&|@PPqR&^!GX%4_ZWhlv<IF(HIe!'
    'T%EoHvo(fE9~iRG60VSb5&iSQFbI~gRj0bFG=$OcVnNd7xEsRi`T2Q;X~wtgprwCAhY`)*m=-pV}l>`blGe$jkMYWvmp%SPDZe4uR+LEskVrG}kdQ!-k'
    ';Gx5^R-)Ka*eRnZB;d{S6vE6w<TI=h7T#B}~sj_qrq)z|%odQ2ZSDvDQr1`F2{zHtHh?-rSHQrl#=1ZGx-p1Bj+Cz?Z*I)tsbaNHh{Wvjf@#_BmUgE|7'
    'k7Rnl3;iI|gY)mn^a$#RkuI&WtOXD-WGs-Nnbrj`8@4WR0S(p!la^Bc;p?4;vz>=y@^HWW@Syy#m-o$>Pnv8y_Q|Z${o4_w<sI!vSe5*srbH;jk7!M{G'
    '$zl)y|LB9CieJ#(<ZOLgw*zl1lpwCZ-DDrtF~IbEkl)`@w=m0T{{2RX1CJAA$=>uFAcqWI;}GkZwm!(;`fP{-Mjh)xk4nac;{x$xWG!%%@(Y-5S+`0`u'
    'h<7ol=8Ziep;A!b!|5BpI%N0plbQ2aq*PquJi30B}k%kl*{Az=NluQkCE}_vAIKS?Hj+SvjK&LS)-9CQ8N$@48Gt3-6(fKlwn4W2r=DbgU^uyiLE7M-%'
    'rLZxV8LJX%M1z`f5QgBk242*k|2H{pI*A#$U`kNl8^m>+~Gz{Ahr2lW3Hom$TQutFf5_>m2gkn)LHU~byT18U$QA^8$<pTojS5tZn3H-c=!W)8iZhFzB'
    'SnI+-*BPFn<Wj780mJyGPk@zz^ih|4`67%9jxZ@%(65qVc$PD@LxHEL`ZF289VC5s5<y3u&CHcm|HCU0x7KvDwZ3N_IJ>W>8_s3w#;DYfxt1IBbmm{9I'
    'pj{Y`lD$wdPgM~$LV>#qgmwlort9l}HOSd?^`F?Ex4!uXV!ieCJB>`u_4R+L5CE;-`%%!F_06|LU;Xz_0*4Hyf;Zg?N>E@Y;Euc}Z&v@I5H%24idv_NT'
    'a(3tx42=+iQ+90gS`@1^UbL`h!iIL8@0AzD#?4ckKi8`NwB+nBkW#aDlgC-TiA-@0~1kleNGQ;XEPpufZgspW9)laFfWW$Yp<}i3kPGz7uyc&W@N21=z'
    'uOPaiecYKrk4)y(3;kyWzxBsFaf1F!y@g?1O)LbXae7YOhLUztdvh!hU*ojU`s|a^;Loa4Ybp5%jo4iULmiK@wKLbkf+Q{Eh?q24a=xSTM7w3NA3Y0Nx'
    'elP`QwiqBzHnRE&;8PdQ4+?Zr$*<T*$mei+e-p;(k7h$`bHi^~G+I>YR1A%;xM1Mri`{6i`hKWsyXf_p=~AM8ObBZ>x4v+<!YBMSSYferFTWX;B8UvQt'
    'darMTvWL8Z~suISkiTB9H_o$8wRbBUZ%_aF%0kz>(=AW}nskq<Dz3L(}s-y2&Ju^lG1x6<9@d8Yucv}_W2N&`b*58atHc;aDQ{;Tg=$+oC)pr<vK1jC@'
    'ZD2`VOpGe};J!E2_HZ3kjDr1npnhEG1J!-hME_DfV^sj#0gs!wPuy}$GFqYwNqRtOITvW(f6Q6n@g@6gn^%vyaP5rD*^cN4Ruu#LEh9Srgv}UK!0rf;o'
    '6$P6tI*?vJ_<3W6->izEU?K7wl&tn%mtK4;I7Uzm7R+`Le432_6P?kJar__lNGy)9Me69E8(owj}c1>UOrLK;%N<TQnq&dVyqMp_xzppgo_IXGo&O!+q'
    '_HA6K$^%hAz3hfW|FWOL&rOyds?@AJ1aB0mM6%1vK9p<PDt#t2sYF`0)QwO9KQH000080ANXqU6(h1Pe>R503BQa05t#r07-6iWpZ$AWq4mrMN?lwMK5'
    '7+a4%tSX)ks$FJ*3IaBpdDbaO9lZ)9a`V{dL|X=igTaCz-K?{6c=b>H<@jCnwoL@1u_>U=028P$orlVXXICCUeb5QydOP~2#_OYbhFV+8?q0<=Kepb6R'
    '{Xp5rfCPtIgXdSpf&=XpJkn8`0|4H9_GqXFhyVOyqvr`mzA9UpI%$qlF-tYH@!zdiHp&cjo#ADug5=IHz*xx<~rwNbhti>lhaN|1L>UQ_r&m2BUyfCOU'
    '7@thzl_AcKKk{wg8S(L~5k_ML<dDZP3>8C?*~AM@)T<pYP5`v$z~7BvR%d$z)%I89fFH(c;$-I9LE<@T>LWYmyP?bd{L*Sb!k+=uffu+FJF>@Om_3;^+'
    '(9E2DCIER2_4(d#*Gnr-0=B{?aahCCk%$(Nv!6z9uWqc^fa3oBOZ2KI)x@2@OTmiF|UiSn-RAY_2p>d!WRt~kIp=Y#|`cT{qrz79s1$9f@Tkg+)23GcZ'
    'q~UFYw|~KMVlac5r6<p4)bU!vq1YM0AjBJv-EDZDnP}<wJJDlfFBs)|x8}{<#Afq>}{3;qxS#i2?X;=5gPJq4WUOwS8ZE3nX^@Fy^?zJ+`{K%C@*afz='
    ';R0|!qSpV87oU=%y)N0K5{chL6|K5m+{m6*Y(sh<FL7wJkB&#g3>oYnB$diI9M-wCzX^rRnz+92RZu8qL2+FNA5mYvuz0zWqV&~{^mV*?-c;k4`;^M<V'
    'OlmYi}c5$h}!!rQ(Ukp+X$e_Z}*hvzp0d;2SL##UMz-iaiQnZrzJBhp?sS1kKB=wSM6i6cCx$L$NAF_jur|f8Nx5<cIfKwQpQw(y+T^2ibuo_K$&W-{v'
    'iJ5(3dqJE4_l>8CJ%Hzr_I6nW{J7nU8vwBtvLFP}i>5Ft8FBWwy&6v^6W;@9u*y615GQ#6ZJLb2$b<cPXPnsyi*5Kn@y5JCtf3I<NA`Jt8jkyjNnB0o3'
    '#Ue0uM<Q)a|cbu!Zo(~E>TJF5YQA+^kUqJ9XLD#Sf|M~7Do9Y`Vw+f#_W;p0r3sBSQT2a?*PNCzy0tb%z<<C{Pl_yOGd27gmRchHpxT`baUX0ctsu<?3'
    '?xs9G@cD0FJ0u;MFdWCh}}Qt`Nq(;|1GGq12fV$NH*>>npM`p6>t-Ens#O*)xf-Ts&P-TZ(v(zB=J}Vmm0sI#tEC<hui$EVd<iy0|Sl^lqoI>j8^^Inv'
    'ifl|)hz2`mV5%y|G9$AF}GfP+vVnHQApw}`Kh-W;;8%svV~#sg5x5=jz!LK74QsS_e9n7^bm9S?XUNLs1X8Zg3}RI_RP*@O&9VX}IG0$7;d0MRBhlG`>'
    'Q0R!PL5C<vu>Kh(bT2s&-4shOmKAt2q+W9{0h>0yV*~KKd)Chp<HEh?dPJ#knYBP7i2bXIyoh)oDxab|=@)I8L2$iUiY({1r^qr0%XgQbo1&A#fk7!+j'
    'u*N^xG)+xq55;Mr!tSC)tFgD%Sp{g-f4}=-<?j1U`HhYjObGBDo~|jdnGlBOeUF$ahv0V0B!=Nr7&FOw(HEUd5nopQ!1kxS9YrDdrMO-CSiAc!<w0szt'
    'zsOBMDF|RY>lXINXh^#6gVSFM(_Y|fZW5~k;{-mJi%#lMmoj06GlikaJ~35?tp(+MGv@IsZ@-m58FHK%`WS0!pVVA43gtI>!Eo+W{(eGiJm(Mj~l)1{q'
    '9yDmhA6rA9jz~)2;SFoAv1Uj$xIi*lp(7z>e$eLJ^@UNp)Fk3^^bQ3z=F%q6=OCT4qH|@wB&gyg<(&O(%i+_WDSw&K*|OR10%Pc5uR7jmo$^l=yWW-3P'
    '}@szo&$MyL7~b|fFap6!5>m9ht`s%6$Mw6(4F?tb?}>#{DD)cS=Qc3IQ*Dn+|L1>TSw&P(&Hje`O6b#7fb6~b8s8n_`?awNK-gwQ%N7TLW1c$2j|t^K|'
    '2PM0E)KN7)_*wy_?ovC=FPk!1u#;H9cbUUu4krRYIVi>ydsoM!8lOc0egjcmRypp4Zuzob<(X47lI}HF?HJtWdK293f$OR$)BZYXplH19JjDaqTTQYW&'
    'ZAOGhgBe6gRXMqdXK%RFFWuV>TN`>lhMvaLG%#c9>rAeSBcoWkTlD81>&##L_Yr$<>-ujxPgwW*FLzmYYyRSwAF}Sj9z1D1GJJf6O~zjLSa)R4*xB`G?'
    'Ch%_gTxzL#@=3goB7wz#~}Ih7rzUbKb>FwHH_ML=7ljt)POh+1-d))tADZC<0yn@fvdx}!KTe${DPg$uRdnu`PJVgtOB3^iVfyhKXF(zzxsJ_QfV-4js'
    'nBt`HTNz?)>VvHlX-CWM|&|>dzdeMU8Sk`|4-&s~@wErnC8rFBAIq7r}^~UjI5IEdcBOgV)G;-&)k1Mb2w=^I;Y=%TKxYGG4A61uAv{1(_S8Ma_EjTM_'
    '|F?>>uK)3cT+m!t;>uUf|GlQ1q9+FYtdS0Una15dyIaP2{V^Ps)aZMTFNIFybNK&lgah7o$x%+xF+3;Y=<4GeGYED;iiMyX@~ubV5~A{1I%(?THvzQ=4'
    'I_UO(8Q03FnpMamIdohr$rYkC}*K;UmOo058zBRKgX^6XCxwzDLN)Hq16^P7xqxsc8c`TW~_#~7vLE~#u4N(M;BAh-2GcooQ<=}h7hrl$W{Ky5&r;WPD'
    'b^!qfN5`3-=4(t)yF6zJs+k0|$d_z{3S~-JJ*i!BqfL#0r?*$t1$a4SZL+P%DK5vh_t=AmP_2*VFaEj1o@{Ni&Hwoo`wrV7P1~AZ{Ttiao?rdx5&P<=^'
    'Q#}R!##F*{c&gOTd)A3?-CnOz7z9+IbBoKFKPOqXbcQsy$sT^Ot)mIIht5Z_vIcNNw|^)bkr8DaZ~<}Ml6#6#Lv3T1FQMv6l~hppWDp2{-Q3$hKz)kvR'
    'xqDsZ1+b7BXDfm?q)s6B+M<4am!HQEqE`ei#Kb)8?9uf7oD~TSxO3zv=)7Uj4bja3FMlzb*I->6(OnbV*47Sf(e{Nh1A<&xBh@VTVpM1E54*gQ?qK4Xp'
    '8a0ptaF%)$=pr8uC})>8eukoilX<z%4@_~nWu`X4mddqCnJfkSn$!4BtFpQD!rZt^1}d>7rUtIs#Zi|>$5*x7p`=T=+S{|U4Ll{W?t=IUoG4x^-h%4hL'
    '<H=1(kt0d9&C*Yz;mnOD7b~?KL!~sVg_2kvBfhn(k%V3uDt$uL0*GVlLiHbWNPvWW}RQ23i6d`JZ4U!cG>oNk$?NiX$*S`r^aPsx%^Q(XKgc3*W|JGww'
    'm@xyFE<im0l|62Qqxc&jazL^LTlo)6BVK<2QuX3@PU?|?H_0~Kv8SbWWK;=0Hk_dnZ^=&}-9odwk7gj+*5NEp`1n3Suxh4<g#Y~Tq)$2)K$S-O+nvMqK'
    '^Ok(f|8!aeIe8RO~RqS6P~cDH2ifY9>U6Xw&%MoN_BVmx%jXhZ#btxc<yr-#?*{OKG@hfY9F#{Q);N@G{%Zy6OIc0!Wq=rTFpom=!!sPE7HBx^NuQkUF'
    'ebGV(>B}YwkT@p=vFq9K?edoY=k{JD#`x*apF^<siTgOb9u)DuIx>wT5ncyP+g$3+1ZAcE0}iqoRgmA6);*p0K}9Kp9^DBxhX7anh6%el-VVM#+$e5-q'
    'U^`BIZ~1GH3KEduy5AIvlcFZcgN0gJ+&&8>~jlQuhOf3V$t3Yw0)lreUhorGi0VTV{)`mW%gRiB@Mm3vI3Qmk2Z;Clq?0Uxn2a=pL?aoRuXvil;a&O9@'
    'UxNTf<RmcjnGnp9kAZe^Pz8%LBIE)j+4mj{NI5KI;T52BP_-$~}ydaT<5v>?xcy23tie89tld9%Da`rZYnJE4U88{5=NjwUZ(jf}Uqi}o>p2tlp!S~F8'
    '$FeNk$4ris5To?N!4F{~R+FTQ8Q5b^AF05GlF%%ciO(=oYx+6>fwE8+mr|pttZtggt+On_TVr<2IDWcKT=R!ng2=i+L@&`gd$M?frp2m>+&qC^P+}tFZ'
    '(m?4Tb&AKaKP|1V8XaDK~c-#cUn@BAG2datg{PDns_)wY#@45pJiEyy`Z&9sgehRNjrL+ReU6D;CXL2>-!#vF0K;+GwA87dK$~g<4$WQr5saN8Mvk_P8'
    'c;;%d++(5VIhWEehycoqNd$=;U(%dS7a9m645^J;Y`OQ9_1oo_YM7A^&i<A$*p{p?IAMy8z9?2^S&+IG>?u1gx;YOsPRShY_j+aD}H)#HH*}VjGn62-z'
    'fNg7FCfJD_Dm7YJ|&=p&yA859NUiJgoZYMU!1)h6V2p9g6&w#MFN-&<Q-do`A_WX<w^c!qWQKbAy`rO-Fn0Y^Fsy(qNQ0g<nfiknQ@4rZd#BHdKtG)zi'
    'XEmBmn*o$sRS}VXW>II4`e&0cTiXX6uV40>9X!10SP92V^GaS?6v135nn^?tyYOzjNtP`b0qO<~I(IHy3V!dc-&2sC*Q1w_^nrgv<Rn>76)r=~DXmup~'
    'tnFGH%pH)*N~TKVsX|8?f`uBeSic8YVU&vGmBxiTr<ndn@l3hKBbLF&f~q-Rz%`sxB_CQDis)8nI>Uh@su-lsbY`ow9`PC|8)UUSr?HIFuv<;zGi)nM2'
    'UC&D9fS>|!j--jg)VWN+a1<~{VCb5HPU9XxSD>fS}?>S{b&c^J)DTxB4g@sIE;BB`UF54t7~=A1~98uM?IjK791{*Npp;qQ%nmrk>Wi8vnfG;7r`7~)*'
    '54bg57m-zBZ;GT~8KPds1AEYsb`zajsMsBBxKFm`Y*%iaIM*>*qWIP0Yujyj-c{1w%I2zR!UR;48VbnpOZttQS;+V6p~2Hnt1OerjV9!`L(OvO#51b_h'
    '>sJ(FCXVS5F{9(_3`VrVZ@<wIX<IlAB8T~LC00T^FOEHCK4OBLZPpwvC~)b>xwR&5>~9JD)KNm*$iME51UCBG6DL0hpGP0+wOBhPoi7P4vJ@<@VHr?j='
    'P^9byj%VXx)0o5@%7<-->TA=qB&efmc8yo#-SjUTm6iH}t;`zQzDwA(=K0;Q26F7W-2b_)wtXV_)G&byX;PbxFEm_YE$Qwv=ANyHI11S$hRT_mxIv-(D'
    '7KJc7i~!V6Iu8NrplYW4A-72()Oo1LYDHEdu`-P3aaOwqc>1a(oT6`>@?(*gi?q$X(3t%4nRU(9HY?E@E!J;9X#n_~W_?8_?K2?XV0)Hjv}I{MXNKoIq'
    '*kN4@b9vgl;U}nw8mxKG<PULTO}pvEZVTlz6Vu1w^XYRcnEL|*7lRm-a*^S>1_xYykN?gaf33*-@Y59NTB*Cq*a&dBDRO98-#ma?hr{=Jg2s4JBAEk3x'
    'OP}wT>VW=wySO@_=`mc*vRMB9hbVlc4sBZ6+mT(E|{fBt|}!8zGf1oU$b1zz-|A+NPCdAnpqyt^%T~!W>wl9wa-zaRcJ{qIytyYGS$45coipNztkUF*q'
    'M$LCj{rm-c2y_O>EbNFet*ZBp_H_&>2t?cXwn+X<c1n2Zu&G3BZ&Xuv_HsjdbgD)Q5YY;)fgeG^HDEoc-@+OTXaLO78)1@#YhY&`W7Z$j;nCtkoIP*Tw'
    '$fE;q7yKKUUJsfNYJe<b<%nalt4Ov=}GWsSBVZ6r<DP{yl_hDDGDHZWXF`8O<5-BVk+xJDIX@U{wPI$825;Vw)_F{Iip-cCoHBXvg)RpLo(-mHGF_~-9'
    '6O+69QRu+wbJqY}^p$1e_<cIAr`z2vRz2Ep?d)y7S7%#$JM_skS;C<fJ6uP9I(>^SwQy^}t5vB?%841StWgEj!)u}s_EMdZRBM~Cj_(jXAqP{JBPVzM9'
    'qDJ$iNbSlh@lnouysQlW7^?k+|Z~>R89JW7RsyY+~tkeprSDoL?CL5B2vZdQa#BXV2=@f>dE(aA+2ydHR9qzBmqElot{#qWEpNVv#Fz9MdK%43-d>;1_'
    '9aXgBoddd@t!PUL9knn(4*mKnM$33PJ`=NEdjU2ZU7C0cB!n)zXeo2}yfb#7GAs<rna|xD<A(Brhw0s<FqIT9Kb`1TJ;LQoz+%1g<{UYIhX1bKq^2{R8'
    'L0;fn)8y=4mKGrD5rA`{qH90m2N*h(4)5;I|7VtXt*H8KtB+u}mhk{Y(Vx6i5%*4E(IrLr~U_!g>jp@w`HH6+{Uv~-;eD6Zwg034CCira^*v)5&vqn(|'
    'y*WZ7aS-oR(V|xd!_5pkJp<KMxKHR*ucFtNAwfq557W14Bj6CP98KfJAY-|U!^k9Kw;#4D}{R9`8E-MAjOjjTj<4^G}4XPMI$3&x`v2$7w)AWYw7SKv`'
    'cM;63x49wN7v&*iT2PCEVcC`)xIPyahz3giC|nE6G`Qs^<Zg)x1H+M>l~Tyb!<;jmgM)Fmmniow&GhF)cSpHLnj2}lbO=j2$CP0wdo|$Hp?$`q^T<o!z'
    '%x0H6Ijn(UXXj+Eo^#6)r<fCKz32!XRT%8xLlqM=l2#Kkm|1kABax1AZYZ|N~_#U`9NalceTj!41y3`S7571rfGD>!kW44vMDnV0*{`hNJ%C_r&J?-W5'
    'UcDZEgaqok|h1{<2mQQC?VB9=DoIK@%nyz^L{ac&GN4wO45`(q@^GF!Zg=N68gvU(cZ^(`e>OWsL`<#y$%{43$_&X;Z7pkVtc*^b+$8i4id|ZJJtqF;W'
    'iHXm;m(N?KDfFGq?_0IP660d`kJLijd%`bao9>EuQA&wAQqQaDywF;6R<HND7P*5FkjVkxl(`QvhRo|RLmQPyDC0`MH)7S}S^S1kqXD>>Obu$O7ld~Xq'
    'I#?t<xQsej<dX8@2cckgs0;Ih1trtfiY#5*#wx+VB*67y~t(e%{U^H%(Km!ylqowHL*4k)^&Lvt3=y1bQufRu3EPPqo;Z@2>U_3Xv?Sg5|+3l`0*JwUZ'
    'y};GYHa-)&B4@zyh5TM(kkJb$&q$aogUb~pQLJauwLr?3l1b6J6po=L%0MyUn=7-1k!^jY<OB+?F8y4CyfRd0czwymOzOJ!`w><3R`p{4-ZK=p;G>s^T'
    '*y$l_(=I>aZ!ZKP^>voUy36&eRW9N#PPOsdb^C+N>Me%CX1LS_;Nl=Q3fy%C}38HPHjTDOF$N23<Dn)2R_IRECz?A9GLI=TX-kQil+`D3Q)0tSC_l*gq'
    'mt*7A>@RVFH9knp%rcLZ)MbVhw7E0=F7vC<zlAH9v-}`k*`sfe<aA1B_H8spsx4Ny#v{-S|nADD?dS&{n4c3Wz>?>6z(|ZTQ?irTqGRyt(9pDW{)k0N)'
    'U=l%d&*8%vkpzNcLYva}W=nYSLobF4r^fGo6B%*4S0p()IhH!Sgn-ZtCcnqU2L6I-jFZ)f){TM&eSpyIVl>fy8lEZE~(haYw}vx}Q}4GC?jbYe?|8v8d'
    '7uya#O@`yMB0p6EBbO`$#;}t1Kl$T=ERv5{uCQ#9}DKLR~hqJ(0)U$c_Ce39#Fc;Q<#)K!;fMUQ@R)EA)@@4Vq!uvoan_RB?bBkign}GbA3CLC4Co?Q4'
    'FK>eM|3g8#nZJG$r2l^m(y2!X^ri=F+E3fasuql&Op{$3<2_~#!e_W6tJp52m{>G77=UWb4n!wI4y&@UckMJgkl@&b3HUPY;t(k(WtbbX=^0b%Hc(*V+'
    'YViNpbiW!E=}uv4RPnUk;%Yi-efV}WHH`kF>ag1$OlZn|BOaSaQV{g#!a#1a^a-3-tf%SCEr9;SCS{W0mQO_T0VvnVVc=$m&Oy~%8l`h10sSDFXV3uIN'
    'Ig!Tm1x#5eR%^zXovQue>a04ByUv`{F%ueK)!OY)n7e@F`wGe(~v)jjlfnM)E?kY+kv3K9e_^pIv`pzf~!@m7Cou#13k(mZ~8RTcDM-WrG?0e4^+Le7e'
    '`rTiDUzIS+5wn(zRCXi<?3sypgG-7A={^5}<J26`fCb&NM3@Sehh+7dxg$+4t6xPyPaDVj$GQyR5m(cqmDZb7wDURTYjLCt2A#WKbFvx`Hda>cg{aP!w'
    'hmkE?Emo`MN=FWTrm%x?t(4qshltY8pJ`IOv0b|umybE=#rN-m3L=b^kQrnrAix=6Af&r;W15!~2q%wwY_6hz3(y;Q?Pp^MLS^$*B^>b7d;#U9`sE$nE'
    'E@N3<Vnbf1{TNnu=2t)W<Sh(#I`U{&O?E*!`5G9A{{>J>0|XQR000O8U`dKy$<GAy5CZ@Jzy|;TEdT%jNp5sya&T;AcwbFLQ(r<wFJW+SFLPybc4=c}b'
    '1!9MZeMqAa%*O6Z+9+md7V{JZ__Xke$THs%0m+=<OdWD38o<pX)RI*FI5$J_GLA5?8tUH%GiJB>?Cd0GQpOICUMW-efNFm%VaY7w77!v4b!&>+|-RiFO'
    '3H0na2XYwia^`=+V|vOXnqr4XOsMdk@-x;~T6Q)biG{u+J4qvh>EHfR9y$+@rWM0+oZx*qZqnJjD0;Vg@(HsK)}}+O`NaGVQ=`q=PyHz&&%|*cL_NTF%'
    'kAs#R(STgfO2iIR|<C<>?ouMMCUjgi{tFkf5~oJEQ@4QdLJI_~*)StOImB&n>ap)9M`Q*~ttvTls^z_d2Lt0L)_emJ9(B;krV2bX%wloS_SFM~Mgccxm'
    'ru-4dYmH=H1MNzcC3Rqu!Ni2P8+5L<ZweTClJKYpXNw>Mtn8CXbad|}%c~oWH;mHc5lbWp190N!mK>B3i@^*K42^Yn{S!7)(!-NZ)vV8>p<k)x^5zpaz'
    '*Yq_236A0E7*aYsseO9nF4;!nK@5T~%f)<}L6kWnK37dpVN}jrShh{n-6A(uIN%ne$2U7@EN-P~9c-!hf=ASUNY7+$MZbsEE%tbnk?CC;h>bE!k98*`7'
    '#mrKm4X&zlV+h$<3ebfpx$fLi0*QuJ)^7y)XCB}{`6o-XV=3x{|r7eMJbMGJPr~b6%%C)&9g5i^jh*Vx^;V?3(SK;Mhn!M-BIib>u`XT{6%&U=Z;Wdd5'
    '60^7~eB30&AC!bUS4ow~QU2g}ni^<f$oBg3N}#3Wwq~M#Rc$)(qN%HxY}5&B%sBWvda9HI+%|gYXJ<dI-$m%~@P}+9LnQYC|VYw2g`bY^>|k4zWn{Nss'
    '>TXG=HmO7iEK!IF2rmD<cYm1)3u%7?3?G4o{FY{OJ=RP@R0>gWuZ6hR2-@R|*J4MOeXqUpNF{g+17^kLZeIJiC#3CBNv87|J}(|w)}cQx!<zbFG!G+D%'
    'M7#o!1D8Vs0RUN)lV`I9IoUl~dJr~_A&9dGq&UDH6oi_Ih#VwX0^zWWUlMZd(rwH+<c8t>e0Z>Z=1QY-O00;nJNs3*J&o^ln0ssK11^@sm0000<ZggdG'
    'aBO9GUrj|*Uq(eQb8=%ZVQ^_LZEs{{Y-4Y3W@%?ZaA_`TbIp{`Zqq;z#_xHGQH0b)#P+?RNcmG$LBvH3IrNsro+JzQuJNwZT5Y7NPk<0_lVf?2yb0so*'
    'a<<P1Oeh=t#@X=`Sv&V@;H&H2A1$%#8GINrZR@Q>jmbu-mcZ~)}#bdC=Ia;G3rS%<+IM40i3~I4Pb`46Gg)!q)vgUTm;Z)!r4m`g-vOSDxn2Z5xZf0r>'
    'RQ<jT6skEAOP)HdQI=EEQFm8#2v`$g)+lJx#-I?#rsDQSjvttreT%(8j1cih$PRt3glF=>-|63fqVKos@o`-R;OPC%<wJmHi+^rfpH>K4EzzS$GV%M5<'
    'kKEhse(L6{|B>EV@<VxQtx>~G^tvY+E@Z8`(!Ji*h_lUuyO{XNt>nU>B43QXxRVZF7<eorUr({Z;I<xZKA%1m=H`#x!Bv&^%Y!fw9Js<y!M;DzHj&|R;'
    '-z-a7WK>z78J^iPLYxw$Uy?TVVSL5sT>cNNc=={p>49{tQV6>M9jfq-xw2XPcq9`Z!3shkLKzI%@OFt;UTNY>v>N!`?cr9mxehVzZ%O-?06qkgiTyQn-'
    'UJiS6CT4ity#LIgi_dj$(o4_!a^A_<35>JJao;fk8Zwcwh!PeYZ#Ikq%SehScVVDG-~!XlG!>yjAQWI(z{d=;9Y|KME8`In`fotR#+3n87&;OYN#XvL^'
    'RF&U+xxff%))<d+5QGlO9KQH000080ANXqUGD4<l>rL?0HhuO05t#r07-6iWpZ$AWq4mrMN?l!MK5!5V=rTGZE$aHWo~qHFJxhJXku?+a%3+>Lrz0sa%'
    '3)Qb9lX3&2JmW6~Fthcp?n%GT<(0OLkIPlp&K;EL0LzNlsA+LOt9aayQzq?hYlf3{O4g(x8VT=%F!;qBYPU=~X=R;57dS|C7F%{hD1a<-~^=hPbmc?_='
    'J_@4cC|-M|kSoKRx02Fzd*(NjhkZSbc<>iRH;QRus%gnWte^qw74h^0s5${yqD;vy~dCya)g>AUj!V`5yAF>*feiAlpp4d`0bxa``Y;ZPj)O`B~t;Mkc'
    '&@w*0`g(R|Y>Xb5Od*cWnKegHM#BomOA0{+nnP6vP*e2Chl-xC#?R(EBjQL)+Sl63|@4CL%l&57f6Xgzl5}Lcm`!X5+CxP9Rr*krHG2f(4*Y`&D_>}n}'
    'El@`MO|!fN>F+h0@WY>%i!VJ3ys`DeTLNbmbt$;-zL`L@y#3AqW4ZW;0mJ3uYxv=-<>F8L@9i5G-`u|O0k;$Q9`%@*{MrC#dHZc}&+t98(b<dsVgL8t!'
    'NK6<6gn`w2Vi@qJ@(t;8Nk4uyzsAR*apQCze7Jn7isY_?QyHseB4qRVlksP4A=3WbbhPVQgCj5Z;pG3W%j#AUF3@5)EQ92YXG{&^gU;auSUd)FlOq|*%'
    '2DVB<FVYGB62ubOR#F_Osyy(xic@3gY_HjLb`8up>vLDy=|XeZxbObDiU5WhbZ+6D)Q>Jm>`yWQDxYM+g4cMo(CiDLTLd77}j^?vLLu7jGE%6{veQ`uq'
    'Xx`QezddZvLzJk!Z^JM&}7s0xXuo&hR`y2~{>@-v$NP(29g75cPCM`Yr#cuV{}22yYw`T;?17`|$(piuFl4hKJeKfy3sF22K{xqTyIicI5(0JdDbHN@h'
    '=7FFS*REM11BOQ~pu-&6icYg;5%iDh+!`X82uWk~JY<c_I7xG*f+wWc*5LjF|Sj)v<Z1B(mmSCE?OI4aeoMs4HDD|fhXF(p+0!F}l_stY8k<H%%xWd0S'
    'n9Id~;N5GF=fpn=U;Nt3G#(uHk6@z%d;3TGr!RB_fJ@K6cBna~U`G(paO8(BHDNe~=ZHwuGeLwU86jq+T%`Dbh+I*KCWb+&8DZuCvv5o>J-J09A|OQP@'
    'h|Kqdt4TtJNrX@%qQ#-s2c|HB+hkAEj9_gcmWHi32!JSk;=jeO}M05hBQK<T(xUrvjXbrB$t56%mYNn_}}lLqY@rMmzaev>=Q-xOf~><XvoxL-o;4-|4'
    'e>axjd`+zq$CGBQP<;LW_l=ALguM#<hdx;;%MbE^q&fAh29~Wn&7yo??1pRBY5TUhCz|GoNL-ed-bf@}4~!WuC-hfWxSPj4}S{KE6$#yT0Rx>EM72se?'
    'Lq(#ol-lA|5U1W02<o1A@w>&`EpW^;DTHfHE>R`Fb{0~SN#ow5*jz!CL|ID)mxrUCUwfMe)%I-o>ii2~2~D;)<e>d@wcG^e@GxGTFt=QE^_DPJD<cF+1'
    'sZe*?y%GwrH86x|Sv@?771YP2gC_2LE@6_B-dsu_!P99UJJ<`Orfw)7gAXpk;I8Fw?!aA~r<G8rQ?|5z5Y$+)Zv31VlaM0V|+wb?3V#E^1`8Az#>v{B='
    '_XX;?uIq#0=hR^OCC-T54IHya7=bUofZ4p>fQltY^jcbSk%dblKu4756T?!GAopUfhwqr5ajVO&kwrh#&yn&%iua^i(d%luM4weU?y*GLMyHc9c<=zYX'
    '8et^-+MkdROHlyVyx-GB(ks$k8J9gZBE$W8)&DyKpQCPS%^90jq6H-%V?*9igQ@BbIs;ywx;<6l-KojA+~>X+CMp~2(i55`;a)pJ}D%QnMPVVEXG>;c3'
    'rgX_IgsNoh#2tM1RAkXba_~XEXl$TR*%s5UFX%M}vU>?a|2SrmdH9u|8;0o0Po#em4nMtcjI`NA8lJ=!jnbpkJBmal8E?P6+*orXCQ_Me~bS>ui70KOB'
    '7ai&(#un?Es0)@1m4>x;i}O-`#vyC_R8ChZja^ODj|3xQNw+KIvDT*$lu=cvj>UFtZ<XoLVqdCR>UhGeSSk@yul?<SL?uZikH!)K6SB0r<_J=`FTDi-T'
    '52~^RlaigA#r$*euU({nxZK$A2kTq|^na_xm%ymG<<5cy!?oe;ctegf<475yw)eMh*64A(ZFfLT_p6i%AV5p0hXN768eL}{vW;@X0;3^C56jn$kH|;2J'
    '$do4tauKPPox^bV#f;CVo`E!xzt8KnqMrCZg9Gdgow^b`If*A#7<}8bucYLhy~4DM9PFyKPcX?oN%JmEzj*42IK@GrJ?5RYXHrwUabV=o8}SDlaR<gE('
    '6(TV^FiF*+PwMHuqc8#2}LKWZDN|=pXG-&+>e5Ns$sLK#`*g;Pg6~_wUOrG-W0wkW&UculcY-WGi!bXFZ#Q^{t0~4Osh$0Z#ALd=aY!pqp3Ee?3z*!Y)'
    '0Kk!?PN8Ysn^u#od0K>~^Sa)pjx@;LLZVGFd4sW*(!Bu*fF3L+w#bCPdOGAYQ=<tHc5uZz34sDN7qV*iu7qqdn3eLon4Irfx{Rb$=#d0JqjGM~OMiBru'
    'q7H@Wn?6{^M39a*|~b#0-N+`Yynx=&;F*kZMv{azbpJTOH&Q6XWwSvFp<A}zK(kC1riLbXL#jG0^xRo9-<T|=!|BtFI{Xs>QR-ZnzGyz4AcFg}DYxF=e'
    'AmJ+p{nUvL)RtThUDw-sFm~CXY9f&1rajS(ZslrrN7CXiCs$u_H<0xA~E}W5ue8sC{JkN5X`!gBTGzrh<uj=zvvAhPAq;4nobk#l~p6zlwMuF|2Ls0g%'
    'e4Qr|HFqlHi2~QD#ZIkN%;$Nvv9jw7Zm`2JCSl}<2s4bMlz&al1Z`GW`d-(ujmyq#h2QF7y$w7XMz%-IA|omE>KS6iQ6PaD9$og}Z1?#=Ujnw7=me5#l'
    '-3#b-a07CB9*sNPg)sfJL5`p=kd(1?nY<>&9Y6CdgUBrWQZ-cB;r~dO%U1BR29Dt9kCK&Ol)C9SL&CPoD}OOK|n(TJ2;RKL9~YJaJoWVEHbQ~Nc54F!A'
    '#!bnT)t{W=+HmD0}y<XKgo`wVuhW)E#d~#}w|I^+LM;dn;Jae;)6o^S+z+A;09hgF8-D7={y|hpId`^v$U(3j>Ycl}{mgC=^VAny&BpYrK*~F>eZ0{@4'
    'K9yoqlk?r>Jf`)R}%^Jc!@9r04L(kxIy^Q0PV^5_vN>7s8(z-H#%65j9hH5wETIu2rk#w^Uru>~m}eVl3Ir@G94zA}X<xl0-O=$qLm)c{Y9@6(_<k_5K'
    'Z=T#BLBdG)`O@S(FN+NQRQ1NhpJ3EEF!Qkxu9bcg(mD`0iZBA5%n;eHE({%aGw5WspQ_7bR-;Z1T3jgm|^i)wHk}K_yUfJ}zj$M&dJezV|ohP@<{a(3G'
    'Sihy~kOUPi&@4IJ(BvFeFmig-kzUs03`~z>b|i`~H7_bsaeG+VYlw^#^egolTOjULvop*37(CBpLb9_}IY{_@Bvu9?Zl$Pa^*6Zzul^{KeG6IbQts}xx'
    'lJGP&iV%Xb)F-6Q<sEBj%^Z}B(=13*x~1!bhFrRl<t)_TdVn3dC^pj5>Hy9MUk&c9=8gx_NcXbb%HHG@@+1mdm^q___3;Br*c9Uc2e1+ZO!BUE&IwUPn'
    '2DpL`(?;VwcOJWdtc;f;7k;@rcVW;^~d}j%vo=Leg)DPyY{4O9KQH000080ANXqU0#rf*1<3U09C#K04M+e07-6iWpZ$AWq4mrMN?l!MK5!5V=r)FXJv'
    'CQLT_zDZ*FF3XD(`Uc<p^_b0f!*;P?3zHMm&;u!#p>BZ=aW0g{*@JtRPr;5=?TH`4@~M0*<DaCd_w3?o7c#oor+=dcv^?cUmVVLeXvYAvnh^G5iVjJ=I'
    'm==49}KXCgKF0-n-yQ;go0Z=2aeQ^rK5NK4_BP%m2-(_^Vw&RflU2A%CWI%eZe&}hQK8K&GCntK-BSUiH*d3B}uu=An8wPuaHm+%B#woOy8x<V8=jl$N'
    'Wp~8(700p9cl8q(X|t`LIkt6RoVMZHUBlGB;o4U4e9JzEFZ){ag?0*a+12{G<Ia&o-SZ6V)Lnp&+8O-t2%l+Avpq*1I=Y2_p@-&+O~YxLIyBp`FW^zP2'
    'c4Nc=%L|gZhHa0X?^I|uwD?&rGIytI6lk-CO$_hrtWyG7kFr!E#0Yib!dPyGi|LkN2-0jesV(p!Z^BV9>CO~Pxw)H76O2ny{6I93lZP}==SWEZf@GviE'
    '(=9*^Z9jceL{(yR+lEJ>3m@C>BdDHYi2k2)nCp);2Y#6~554;Rj2%Jh#+>6(8I1Yl*iKx1<wxS=rwaht#@8iT>JTzjh6H?*@EvJ<{SpU@vaKHubvX4#{'
    '-^KwYhmKjq1tH8QwC2z%q$w2z^MrJs`x_?Ub0jl+7a=z0#o%sA=iuq9!$so5(8JJK(3j(V%&t<d+j0L^mwqG#_M)(`26x%?b`jm@y<Xr5tPEB*}Nr{Ns'
    '2dZsx?7V=LKyk5VnuaK<P?V3iDwk~}e&@M}c`8R^8_8b#tdUUW`Y{I5_dj0s@Kn3tUhl>yznutAj02s|)2O!OxS4|zi<+56qw#8P(wxgdwQ|LN)<iiji'
    'KNmLk*{wm>Dmr@C)S7y(^yEKO3jba!e79V9{aN8@3GgfXESn!bJEkx%;_RPem%${C?N+}C3)HRFX4^1ZIUFpUND~(RA{Tyl^p1U|vj^vf1(Pbey4Nr|I'
    '#6&fM|TlH;pk`f3jq|clKdQ5ESJmh>JSj)#*I>m+?o16Y&~BjTaRm%y`4?csBG+3$wB?$jJ>dpV32EQ$EJQ@pCcj;hy@^>BQ3q_wc$Z|j<A)sDppfRYJ'
    '!I+n&|@LieT!1qtijp)PZ5JFAYE(z(@;+IBaT`MM+)1@Bqve*X`c}hSvq2*=+#^+%+!r7Q;~g5wM|edcbhnzzTLwEudXsAcniEeYcPNg0}SR(^FG_2z%'
    'B9BK6<&zwheSDJ*4(SQO_SxPc*F+RYa_;#G9X-}@f$L)+9fD~I4IK6|D&tpnCbz-zW-c%OH)PW<M;2N5jTkpQG8^w&+F<2=Qm2LRR;lAGKr9M*8RHIp('
    '4Y`6z&cMQ!$$RkFO>~>{$BP%w)3oJUh`Q7S4Lu!6tw@GsIgZj4An(q?4z}8T7VcWyzJNIh!gDQQ4{SSEiVDuK*9bf&`4w+vejq%lQ$mj2lul~k5C7tor'
    '&xyl6AMFrpeEH8kIuU5`#b@KI51WLt0&jfvE3&mgnxo&6=J@Kr5p(n&sXl5{Yg@t8o)~WRqN`agL?NKno#5+Jh8y(!&N0kiCG+8C6_LHN>9anw3~ONOp'
    'T9G{{IElg;a{81`o}QSW0){GH8h*FjPcc9SmZ_9fT?}Z$6tQHW{hqBf_$gfCvAIt`8&RjW_x`3X$QIvgb2<`7@Idve9TZxiMN6Oq{Zbtr>9eF0k+Oq`x'
    'Bv$r@>Ojmw#)K*64r00vMbThHSgY8GQWwU5&2o@>7qK+zmFPaL-?PMI==G%AmPM%J}6bql-Mym)CPFdc@GtP2D3P;cOu7WRGnJ<bc94;U8QRwx#e|xm;'
    'Q<6VK5s*T4g)(6mk4aS25wHVwq<Jn!i1*wbkNjub~TTZPx*_4zWu`b>9L;Ca~TYh~7jjy#R^gX9$Hr`vP7rao;q;j4))`J@Agh=Vz{3qviJOG{-R2=vj'
    'bW%|ei_Q@X1m*bP?z!$r;yIRxm`UULHpULa2uTw|s1Azi-$_k9I4VYu<4Z6vD6wyc&4dtzT!xtyuWe_>|J4vVtj4=y;_v<^gMi#i8|D5#_IUI5_`<wIo'
    'pQC&r{|31cNBLk1GRXq+(?xRh%h5Mi*Erd%dJbutn(NlIj(%rA!8i1OBxF$f8riJxB8%EK0I5KB?vqzQ)ONg@O}<td1}#^;me5hA+b=AV?nPlqL|)A_N'
    's9|!1&{_Z;Xu$q%QzEzI5G7LVt9JTEi?fHx<gL2ZebxqT(57!R0klrweT!N6=8)uzcpZF_cgMxH0)kHC&QuGJ*<Vow25L42><Ivlbw-Broi+#1t7(WJ9'
    'txKHtQUG!mN*bo@ZOcwl+~#x-(!XBk#=3kO}99;u<MZGt^uv`xHhWp0{D?<Q(AF@e1YQa%L?uFsvu+6(+VS=t9Ibz6%hVzda<SH9)mhQGb$t97dN@V(X'
    'Dd!^3&ig`vc`!`w1!t0jCK=|=hzeQ)p_uwsD#e!!}LTzho>bj?rZ%iW8o<ixhT!Z8RBh&s&|u)~FO;I9sG+aM&pDERDw+!{n?&ky-^i3u(P%`b5N;Xgx'
    'Qa~>l$TP!1C#yX{Vu`Y5%u}}U;=u&8;>=8TCI>*pb?1w!Ox(S;=FH#r7=fkx@Ofnhr%}51*hC;VvTec7Lr2yux-Z2>5L$q8dm*s89@R0-Fq#Sm@g+ZVu'
    'HUrP_kZ40e5>VIFEXoRy{IYw7>%tgJqipsZAW;vMI)>jH^}QmR9a=zWX1|z?Q_+RX5eGD(7eqKugp*@20Iqbx+=j<KBKpWVpIJMo?$sYux5&TzjvQ1gT'
    'clpweXPXy!Od{B;Q~>x>bW5V5+{rh4>00&;k08<;*$;$V<|py$}0xZX$&V5>L6r*6PaA}s2qaK=c2aLy5sLW?5U)&L<Rbx#1lFu%wEm$=OyN#Vjc+$1C'
    '?{oY@MbCVnXy3;?rI6r3Ao}TZ6QtJCGq>Etf?CSuDpSBfuwmz=!<eHYH+-Ur6r>&6dkqBySbBPk|;yGvAiP8GKnH63sF?I61d#SeZEEhXK-7e@Iy`6I&'
    '=vW~V$k#Ad4{IO4<KS4&=N?M6)0SXd!jy4!S&F69l=$QbhBs3teJqhxX~`gA8u!_o`zN(UqiICY-@+XHONNNfvd6>_~b)x#(&OjzRL3VCQdFF2CVzCt#'
    '%(1nU-RpJ!>gDQkVnn(cKlll3`nJkMe0flAO9&R=cRua0gf&5N&Ci6vS??X*>jtI-$(z_saqSY#yr*bAC%yAh<gjYdAjCP~ui7_;lu{dEzmsSWGddPtd'
    'N=5pHE-<k;M6&3Ct(#~@k22IDIn&G@;9}IkfQKiyFAR}Gw-M4Hhw4-im5op_wL&j?nscgqMcR2j3JQ@$i%JynPcWYa^8?E6d6beY=pL83h^%@6SoL|~1'
    'k~Or1;*4`x2?78^MYYnRJ>E#QuZo4wP!oE{i6os%Up4W>EmXznbB|b;5=oYnF@>iOWEf^<>9k$HXe%|28V3qEKcmBe$;?DJ;UjV{Rr}<EQ9jt$+~)C?;'
    'G_;&kl}ut76xooEbY=qRKlvk0Pdp2%V_TodFlA1Fa~W(SBv~{!Z;)mQth5m^DMuj6d1T+Q0t%$G<?Y3ZaI;+&(*=^Q$HHLX7r=@gjW+;KgqL)6dDCW>}'
    '=&^SV8c<n9`l;kH4)O6%H}Zz5fX7?oN3{eS&)*71%-``rMQ7d7r_x}5<+@zosmjti*%^A%lV861gW4L|*>|MNe8L=Lob;_C+_2fw5)0_~lDm_EN0xFdZ'
    'r#)lyM>8}Vg0+HO74PrRxxj;Z+M>3NwF)lmtq+VVjcWnm*Cv+rAjD2#8G}gbk9Ao{1o03UUKF^h>Ikkt#0y90}&mFDHId1Hrk8TpIqBg$#Uq@tj^d@Lo'
    'j|kE&DXf9YQ`@Q@p#Ayb&hFM`<zS0EfF`iz(jsNqF_~xO6aq(@gyNqVY>hEnBtGP4Pr*Em=tq*0t`c>oGdF#^=X%CTzi_O3=elksbwoQewPW2(6-T%Pg'
    'fdeoOeJVMaA1N4?Aovt+rY<ZW8?4!rJmF__#Zkn?_`?j@;<gNG85a!WRQt((7y2nju3|Hd!$fKp)R!H<ar8G3>9KzUsptk$xqRts0TF>(*Abf*?C?-<2'
    'L-0N$;qXz6pDy4~ca;zWh~>SZ!nUcNTE7@zsw&${An13#_5pHpW+P^+;><p22+$FWRGjfL|^~?>DJy<OfzepMqp1ie)LYNO^ZE<LZ2b(3Z-{l(np|nMm'
    '?mD$Y(8-vwbN)Zzom$*ch*DmB`pf3!|l5*3Fify8BMMiEvIrMpZ-!UhsSZin)<O0pJRwG-uPaj5`fD*1vQg363w?)9Z=ijnk-&(;H@og`t02CqyCa>n('
    'U>3*AmZ^loewB1)Q2ju~AeHO<z^ebR+G|-|=BYZ&4ot?fjlb0Z4;koS5=h!$43l-5-jt`iOwzF_nequ{{qRc)*rd#suvY}ys_+}bkZ=8>s_*4YY?71tk'
    '-X{S$jg!+rgqMknxU8=n6PXB#Q2_7ym_~9BwpPf-qy0jDW~4g_V^Xe<YeHbl9~#jDJ8WF#{<2sm=<{C+&4#lvWaaZDT#fQ*-})j6*z~|pVAB)MON!D;1'
    'f)2(U#hL-GifOGGBD<k5+M?{d@$K!1S;QjmV_kcl;~xW?N^z#&)*qey&W7|eB+R5yiK@$1_apg<)>X#_DUX=u}H21;w_E$xkL7A`677$k}eE4zWk*{Oe'
    '*fafHTh{)Q0h}UQ83p5|Dq8ZkwB7?StoW7uzjn|2?t{Z@maO*2$qiKO491u}7eWqq3%U#`ymo)%Tdga-+WI8<@obik^Lh!s{jouP_|-bM71-!d8;szxf'
    'k_R#`MuXlHshiQ&%-M>VGy-bif|vv3EW9sjc!Zs0pQ!(fVz*3ISU*EwReE+|olyR{mLxqPAbVUKPN=nKW2EdbxJaBBcB0=Q|{ci3-37E5)9$98<3%nze'
    '+iXn3fh%e8Vvr3=vkkgq1PB%wyZIZ_J=*`+T+20;t{-Q?q>RXjvk~;(_9Al{Xo@QyM7yy2tpBegjp4{6RU;RC)-8*_b`hM+N(W$)eJ-eluEH)LruC_At'
    '^aN<PXHv$=;?Q08G7m;|b?;DkFjX`tW5n3L(xiqqn1Tb}c3@wD^ZLOpV!t_YREh`=wsML_i&8Lq9cXPpip3(#QfsovYv>Q=v_hP`5Z9@-SkR~+d=(w+3'
    'G^W^a{vgpLgT%QmVKVfhXZ5}@9*qqX;f~D`Wf66@+98evu)FT#*P<wY5$;lcjr+yc+R50tKU4T>}KcKsRrM(WcU>R7iP}z(w{tAHQO>`oX9{5LXYP2>C'
    'il(8!G_xW&ltC8jtJ>0JrI{GctiMyI~Ui@KG^*qJsaI0B95)7*G`pW3&1S7AP*xhkp}aZ~E}}2aZja5l_lw=g5hnn=g@+5+{!DhO@pC%-VmqIY*w*xjY'
    'T&uqiAl5*1m!(3?Fk8WQOTfcGqntd4LaX)QbySHnD+-1E=h0byeFewVbyS0AAaLSHD7MqBGsN#s8pB*$#wdC;qE>I#HGhUAO|;(qZN@!Ft#YXrm+3tnN'
    'W_X`?$Tzt+)<BT(x7z7zLWuW*;3=1};P$u8Sn2=DUT&6Lsm`Krb>@Ip09U4=RXg20wyMpsRI^aZs_0=#ksc;e4#5>wW;k>X654gQ;;UX&BW0Q8_$?N5_'
    'w&-PuPM}*@CW(>9tjmZMoJdi<p%Jj);RF*cK&$P=xM*rd!wRUYcF7-E5&OBe%20)exGa>1r8QD%ooOHow3v^PlhbOcy(mo}8p6bpW0r7C82*tz@)C?34'
    '|$2mRVi@4O|bJ56LwGQc{ba*c>=OtQ!n)4XA$#cP<B<ZE%MYeYmK%+#c`7g@@9|H4HNP`G1q{Hx`S@h=Hx@#qxawk(;i>G?*UCZ@E5*=9`L?_28Lg1K8'
    '%HQgfBkpk&9j*)d05#iUkO@y6XZb0zIHB_|-s+jIlV%Bj<>-19%h_90TA{i4hwDI~yu#=rxtWT1iGglE4Vy7voG%H(5_-HeV#2<7kMES|#(t5duY2w)='
    '+U5SrBayfbUmF*jgPqJnUeX5dGVaQ&MCjY&kJ;;n~jcPQ=UID{t}utT<`Qkx~DWJ^p^#})Q$YTj2VHnQs%WjpTprFPiw^fZvn;bDp4bb{+w?f#t*I~K4'
    '6zOu|3bDHKF!YR}kU;g(7*&JVfkWX|;B!r8HqNBe9GQ>M3;}T&g>$1$B=rf!kwdt&~yj4FC@HHi`k~r1`y!Y7>;G_w}!*>y5He+-KQ&o`yL&J!Gf@wV{'
    '8zoVGl>V`Kl>TS)KMdGder}F>yTfBhKAxy&=C#aPrM8t2IwlW-QkQxd+D&R7YO|b7*%Tb2tersLfj}CPH;3dL$%^l1XQBJh15YGNQ!>538m0Gh3_n-Iz'
    '$MZ=(<Cx$`;HF6T0r1Y&Tw>>wmR&cq_t`s?9}c-D{5~{YE?Vh+o&F7)^_zX-Arn<S7|(JJl?Nn)`Hj=v|lANAm!p7)(`G)R%;C$E{u+xv6HRpe&wLC2i'
    '?%HM;_{!-bpe$ybdN}Cc^dc5Z-<%SQtbA3NiN6qU6FXC`r}W%-Y8I@;7KEy>ll&<Brwpjc2@*`)%|T=5Eg1$7a3OsO;1ZGi#f0Abku6p<zwzBhEjV!Ih'
    '!BDr&8=QGWnPzB|798HkBryl*9jX<Zw!k|yPoST@B~tU^lq`8xPWUz~u7Txg#TBc-^{1XNV}8&Z7fkqyeM6$%7V;D;93MFHL*g+db7I;w3v%&g(RNi7c'
    'Q+aPz=x08Oy9P7*){yPz0Q!ydWqFz<|9`dvQzw^`Xybvib?EbVpZPqIddN6L<nwN4i?$vj<XuCaNt|{&IcX@yNrrh7O6RK^(SqA?kALNz2eSVZ{oo>oh'
    '4y(W@w<-sZp{b4=t~vcLkGY9R$(*RvWjcx1u9GZ_SqU6a*`e%Uy=RQxr%t;ckQ{9DU(?SYl5TtS0f?4xZnQ~jeECrio{TR)?&pieV&+eP9zwjI>Ufqsu'
    'YSybQt(rL7STFQF-rzdUd()psyN)rj~hKdl+8a2vMPs$w5T?R8eS|-tt{A}=5MFybt$m~c?Db&mM{7g5;RlKU(2LSp;&UWXt{}|(7l>qSx8I~jHZ$RoU'
    'nwG52^(;6gIX;-`^vjzq2#Gdh>|fhd=+ZMslFd<tJ#z>8?{b$1Ms-?$1)iD@b{13M;5@En1G$UkDy9lnKoclSwD|c`-;O#-dIDJ;4U10GPb?uXAwi9*r'
    '+QX^_3~)lYXwu6~fek(TopH7BGPoV^JKXWeSi&0UhYiob?qSVd-L3oqc*Z9gYz5`GHSsL$US{T7dvIF=-&#&Um2bnMssu|-2*Y+uF5_6TmUnQ@yX{;W2'
    'Xi`z>-qHl(}MbGpVTKS^z`Z6UEtuI=MV9&=_pP|=#huq!S1yyu{ja&E<eB}OivDgy#lgFLfbMOJvRu#@|jEZPcU$whyxZWH&(Y<E7VwzaXjn@)$v1XI0'
    'd%Ex}&CMND#c_EVIP|~Kk5V<9EH8Bvt4E`pLk=CWbL7d>xZ7-tP7b=(+`iSsif1wJ8Hxv3H;9+h>N<9(>*bzrRd=h6Dgk-r?#?}eRlbJbvT7_Wr`aBTY'
    'PDHdDTd|HU%7FgKBVD07JUA#RwUb4atFO-813VZFaL>n<I4{XTD`|2SXhm)@?d~8XwLsxlUDAbFZ-S}tbM{JivCYrg;)W_bNWFU9=0gDcew0x&F~^s<B'
    'A|c(7oB{*KCBy8~jxq<R*Lbd*37M6P`CPdB;AdMct~7V>`Jl-)ImTOdCWQhv*l8A#OJ4N>y==mYbuU$|G{X)7T@Y!=01;(ckrGa8u8R76TCl7juG8s29'
    'IwJpw?Hv(G<<9XT_`SAR}}qCgI7k3NA%ZRS()P#0S#5AYl8&*;6r9~@lSypPdCgh^!paT&IR!!U;CA>@F`Xn>U@rz3R2ib%}aN*}Hl9o_B1*68a+koPq'
    'BSNAl-L_qTf9o=<-Mrn-FCW}jAV{#JCiq(_^M0d3l9qAKxyW%)nzi7DhZ!SW=7;F`J1fuSfry)@?UpvJczf<4;-a)GA6nVkFbr7U??Q=h@s%ThEv)4lJ'
    'IVENJSMJQdhU1q8)}zz+-_FOoIE9b*wQKu$UrqAyN^6alaS|QAUy+YDD4;3%c^mC7KBFWC^t2h0*dM#6H_gMI?Bo@6M^(6OWAsS}{k50>+@VK67#H#Ry'
    'YLnLv7!RV2qUKa1*c!`WklD$Dwk1NqOuN&3RDxKX#<^345ghURdVf9_NXJ|eZSRWGNcDS+Y!~Za?IAG@VaxXm6NCeqcuP~tlBhRrWRdf@*Zv%oWYkL^~'
    'KYHImgqi3BlyhT}IiT%1ah{$Y>LvPbT}xmnX9#5H3;np3EP(_$v0ZTrN*mF!;Qcifel*2JN^k926+ZtVPxhEMZC6Z)%8iICtDUtU=p+ky-m@uMca%-C7'
    '}h7%!>VQi{@@m^QVj_I0cEaZ#$wNo&qWRSiylSO`gP`6{Fs*&ON}euIT_yrfRdnLN?xpq}}F3;K~+zaa!^k)c{uo1iQS3?^O>C`mtJhbk=2FVHM54?X!'
    'G?2z5j_iM>3RqnImVLqP}W<84<#o~+A`V$I;D*dUcSv1Io$!~IPT42D3cF$?*`!%Wr)y406(}H&pu5%z{SUt@=MD1mo@L>nEc9gsvl;Uy-c)_ioC>l-2'
    'k_blHOy)<*fS$Ctjs?jKsVo)*90tcIqFud4?X(g4PtRp%^YaZFV$zLzUSgTL$jpFQMT&+jP)iva6~uU<2r%Vhc>Z#PoE$3m7Yc=JjIpt%`b8J?V7>LMX'
    'Lph#C&G$lv5=<B+7Zo>i1ijN!;?S@f3h<C%Zbyxog%|WCG^QOGLsCy5EtSl1WlCV#oGF!G)*1}MhZcaCwrs!`{X;l(Z}8&fB2?S<`kvOFqU(2nNw=#j2'
    '425BVka=h|xTy_$3kXk`2K!+C^}`V_1cxdQ@amkd#m9VU|9XoG>O5I34#we<zTl)N)hG7>kNPEI`^pVvgK8$<idWf}hSteQJAJvu$7vtgO0DX8h!ijj&'
    'hQ+}^1r<>4hLC9rKgG1)I&GI`^KJn6-9X4)u4p~6VYo+Ou96lFgDiVI&XqGXE|E&@S;?AJ(cS4jMO0Oy<S<P+uM2^uZ8ZK5(u>zcFfL?u>`SyY;=Ai}('
    'Cb(ShavPLW9t<RR5F3TtJgi)0UsVJg&BLz>Bvqhsgdg>S;lfXa76<k;wV#4h>#tkCE<a*JjRjO#|CUst>f_+8Gk|#?ji)E_4hxDP2gHWl7;>i^EuVI{a'
    '%7MjikdZthn4L>lrf!m2Nd}?Vn~Ok70F=rdt=1OfE#n)&L+Gc6zFa^lv93!D_Ccup^qU}*M4ovMuvnZ3f4?TxwSdooqz(j#!bm%IZ4;B6JexuQi)9y<r'
    '8+Fp$oHj)e>z@^D&!^8)W(S?3{bW`b8(!*-PD>m>hnV(=Ls8W>a_4I4@(*(K$;iL8Kw+BQ-y<R5|?jGePqwZ#a=20L$p^g);|gsc0KkrVJjvaHS?s?T8'
    'W-KuaT}7rWeEm1fuX$+7DGAm4(%*;Yqs32vl065MfA*79NsZoEvulK(vIR8{8`Z3UzsyR|9;S_tz9w=+xwlMFm-g{j!7$T;m)us8ME>UgK80>u9GmR*)'
    'Kyjp3Sz4%C7J)GRk$!$(SL#ft(W(^K2WgN;bUWZ_OV$vC&!{^B!@-gy%ijx4h2Ov2DvP$n$Le?6Sx^)f3D0d*SHgPqE*5^)^u+|L=fCh91Acqzyu_Wb`'
    'K`iQkmr$nGw1@r4hJ4t4n*ONn^{=m^rp}lhhbcm_qotXVOEzrq7&m{A`SQdHua3}sLV*Z>a*eMxPWch*`(?zfIAhd?lLim*jRq_hC3qr-=Hrd>+)b3T$'
    'z987i{Z<&&arn5lNzD)VBs-iYc5b3aVCF(5%SCp4?N%Ox6mYGoBpY^T)4%5}wIs=&<^pUFKy0A5)ERDYVI6u|X#5V3<YN8R9q1abfplD5dbeTwRZKJ*f'
    'J<E%C$!3QwaJx#_!0DckWLWx&<}#&ZxneL?hl&@k3*^1{#WkNu(Yn*wms?uVNMs>apLOUrtnp|p^ud*-4-96n)b0~!h|V1!pbBsEc@KlTc`Rx|0mhu0{'
    'lvIsv*uz5zS`#x2oO|?^spDyK!gFA^#GOc?;XO?en0@4Zae7m)@ckU867haO3Z>uajR3is|t8_;=NdM1Hdx?iGJGc#=A-;X*rpZI^%5VYnCT+=xU$ACK'
    '*0Pz)<#&}cFr&b<CpK8EVC7PN?q-1A<@OM=M3$VFr~Bi*3L5PgK9dJ?KfL&LH(@>1i`dYryb49E3~fDBR?+VDnFyj<32b1b&d(b<)Lf>l3=NTC<%Ve`)'
    'T>SqRZ0DR;XNv%D;`ZbMBy!ur0%YQWKF-^I#=b(|XGkVYB9nyj5rGoI!kBX#$aWGvp8-CPW&*l}ui9Cod&Mj2i!Gbg8kh(7sOc%iC1ls7WEFU7a>&&aa'
    '$!|VVZ9Hq;#kw+)X@^moH@oyYCHObC{p?B}ALH5mJd8Q3F0@OCOMNu@ab<E;>V7RAj+z{a`llR&+Ol<*R-30Gs4pi1mEVv|=_V+#5sOGY8(+OuB=P7|J'
    '~6sEpaR@ig_-7)!b}w>4Z@1C&wMc@3f1o+#_+@zto)BSL$*p5sl0)eMyP0xNb)ufnzgZl$@>QL3E%?6fZ6~zUVaEHkK7JuR*Zd>>2}|-n>xj`IITwHp%'
    'wpPGb-~4x7`LmaG8f)?9KKnv2L5NF(Tm_>^kr}((T|mX<%V2fw<U<T!W0l@HvkOKGiLdy#X?)*`mToYf`x@-?DBEcn9CM4J()ZmX*x|bNH6E563EqinK'
    'C3-9apn80;KLIA$aW#OA~+o}D_n$fH66;-kP0xiB#HfdM{N6AqKM&N%}EKb<(%G(*xp)IE9N{L|=a=!tZ0fQpSh`S;ZM1G?+aWzuF-%qtejZnWN~>3iP'
    'jQ$SvNS1$JCVFjKxKSSa4yKK_ZMy_z4CCbaWX-+U7)5Ala@Cv;C)E0_lmqshnTYXviz{VH9{^GqIQro6=PJsRVN(<Q&oe-l^iku|Za7ORLD$McKU(;lR'
    'k39LRU=~GBEdzOpWFlsWsnH(+E~sIzyrPus*Xb?jTfhNAbOMEuUNP)aD+aMo$dhbn_{`4X)j8C>oqZ}?ILvQ^jSmrw@C16JSF_!Wtcm_0b`>QvMA1NjT'
    'p?Wtgju`in*HGRdL1j8LN`MocsPL0NrzpaSmXx)v;fiWOf!uZ;rGK+GYu@&(b?Ve6ot91C&b$*O@=7z|K)aGK$FEH#>#!Nk4O6l`(&$9+a`yjw>Gy~@y'
    'xx^+gO|D`~043`91_zcsB2MRlr6+Y|>O#!LsMVBn?_jowXMkokdr-7nnGa1t%Lok*z;@nwLr{-gLwmsP#YylxRVknP@bcJU3{qoRw%<`x5iI4`<=q9kh'
    'S=_aITg<r<8E&`jVCDUl7JM4zj$hxzzic@K)&%3hM2$v-P6omM1!9rU-v-kt{eA*uIWL?IF0HihZ%e@Tu<RER(>#H#Y&-yZ#>b`PbEPZ}h+fdKRiE@~V'
    'nVW|Wz97X{v!7Y0;$wwyKdyv*_Hef11$vg7l=tFC%NbZfV{>whu+&%(0;H^Gbv<gUfWAs*CSgB^3J8ZFt#CS-?NN$dVPZ8P0?+l^DCjc{l9>_a|{sp_W'
    '$QIc==$XZHjKp`)B#jn5q?qTwfAa%ih|ws`=Xv1(4^fFT+kgG}Pybe2JK3+_uM{5F?^gkNfTg_y;Q8j!=r0@e(EG(+p5PlO25?c8Dyg1SYLC~`=Fx2}C'
    'avaZWplzdla;ij+$2ofaJ3#4MS`_bX@iyOhGX;c!wyZ@vkBg%Yojjg()_)P9-gdo<g8~9lU-xa)G-fBVxpXU^=`?(5un9N`9Vj&_Q-J$PT{6%E==K;G_'
    'iYJ?7JzR6Ta*KIJE@_KNbySLyxaMZqE61h68}Y|8v5kmzh~6a*iw)@fIqe&0ux&<?^4+(RaJ;(Z{F^8Mq|S^ZlF8L(@{ub9&q;M5XhHfPUAoG@7ufRH{'
    'YAkx9W^LyqGiC=fl<3slO8F)}bE#PN)ZE`XhW3$FFBJL_NuHh`|WStI}M)_{#sH0{%!){vVvELN>?g#<r0K^aH=q%|xB&pg}H%%O0Q4~cGqOeTv(Q?5#'
    'FB#EyqFm8lK9$}e9;^)5zg<U<Vpd>6?l06cX$k+_{;s%iyLt}CBq%%^;Dcu@b)uzkvg>X9mv(bAtRyfv<L6y0g31`9o%IFxH85vULxVbzpSET(4GdHRD'
    '$kK&)P5pTKW-Pfm;LAxS&|rQ{cL8k)4LuY#qkkYQzAwkl*yBKzcTq$S>{WRIVEmCVT*TliMd31~q#@QW1#WtZ*}t$;9fmT#JRe1$sfPf8HrE*aBZ%3wl'
    'un-6SDM@w4@{bJLx${V=j0VteO2f3cU>+-@a*0Wl6D6xqFUh~5fguou`a$hbL2@l+oyTTT|tn!e810o?od$%ry+Qz1Ol5mQhrI!LyUw9Gryo_xwAyat8'
    'yLNh56frdL$=awMSff-E<)cnsPfZPw6f{=^n<12bF!&*shWdYUVm>H0m`{scn(QPGh%9cHj%SyIXxkc%8KBfqYTpR8?M=l>XNnk&AGooTu1ry3u`)H1H'
    'icxojybUj#Rd+>kSIwhL1Elu4yll=qp(6RXe#8^5%7Lcm*4oLGpU5br~ZIAANl)XsPH6E6&5A{Yh;JDch~mFoJewil*IMdprgbxq%>V|Z8V>#$g5WD(6'
    '*6%!l=p`Cr5c>tJ<z@;Bh$=JEWQ|n{?V|M%o1^`9-EI0d*SJ=hVzS6IGwiEF)w-;v1q~)OpiPcnZM6M4V{j`C#VyI4qLNrP;xqZ8fNJJ{#u48M>c0O`z'
    'sOVOo7^a*Ufy&0e^n#-xel@9*P!+@)bsXkyN}fg46;<MWGeJG+$jzhzxoG|sObTM<G<0jA(C?&qs1-oG6Z({gEMZW@?SK(0ud$xTi*A%1twcInlHQZDM'
    'pH*CEtj*g0ftfx?DObODRKrjbkjUQEDs_wq<~$^=peJ{_CVgkP<k?LJ!dhPD-588y`uRdg>$2YIFE>YP<^mdeVANoJJP)rLp;x8i08>UjfH9Z5i#MW_?'
    'W^{5*QF8MU`L2xW|O7nScu_=wi#UyXb`?G#gWKXRnM`$~f{>RRk|~UI!#FxybQ0000PyI2y4|ZM^-^9KDA!(r+UdBB$ia#6*(JMEYb>_HZrn3d@A4Q*f'
    'Xc>1~VpnSMaLULUk{W}XH$bGj+ZJH5oW8gG+*vP|=+SPr6)`RAjnVUZK9MgO{{K|d7m5~%|Aw2*WoTT1S1VsUjL{5Z%{Ya6W=m9YGIB^SDlMYAoEDP+B'
    '=s*0o)woJ(^T~-$57DC{s3i67Kr-&3>Vv&OM$ljv*mYZ_DYWnT72?_B@_<X&D#))b9lP-Hz>~<R1R)IHCLP`NFobY#qW4;I<QH4&u>(S8xEiJQuXMi@H'
    'l%}O?EHd$@q?!$-Yh0t27AqMG5EH9M1|s875-d{0d!CP`4xdaC({Bxgm^Cgq7*@+TwUK4ea7sil{wOS2>p$U#JC_tf9u&dV7)yw29r3I6B2!zf_VxP7i'
    'ImH*LZ6C{hSAruhuigs{9+S2&+VP9s{egBL5WDH=NE=#DYs0DrlFA|vB;a7Do^25VOvAu8J>xidF>9~869|?rMNBXlQs?RHq7By&=9CFZrZ2$%#<o)8c'
    'xZ_OtY_9e(h4&R{9lhN%BQT`d~radDespjIqk5ODN@VB}>l#Vmi<an<Yh3{TuEVkK=(k`K8p@jtQRZm%lBvb}SYGc$IDo{fgVNSQbjoE=uKJXp^*Ukt@'
    'KwirXU9C!A_;q+^fAb~4NTL@t;JnTXwDii)z=;+e^&ji{9%R=SKK@ov4c#bGsp|M+qIw8q9uD0(2nL{?74f(T_%en_uUGmRP0&pcR~biEi$`w9!BL@j@'
    '?LEoj7w9-u$(yhj_;Ie9J$7lzSfJ{uM48fP63}SUcA-fWAf3rdM59*uM!$X4C60DZ!C=&}kNV_4G+L}*7w$gGm@6E@H1jgn^G7C<hp@Iy<F!o%KF`k!Y'
    '55H8wf{@|bX(<w-rYJ*;){k4MMH><>$Kr_4X@z(5D$zYC=0oKQF^`z${ZtMQA7e=fHlSKme))h6^H2ZapcPVI8E|<Gf|mo{&2CQuZ!ntjESN2AidW8H<'
    '#YU!IdP+``n4#nykzPZ3Tb54cI)-~<Y=E%f^#s&1%kpCsM*x1W+NPNld56tYmP^1cD$6Mx&%h(Qk$jz#qvz`FBVm|yUkMBF|7bbJmD^xB8O42?~oU{Ot'
    '^0^wQ?LiuY}chJf)vXEFPCAI{-Pt$;#711S#NNwK03abpPfz!7z_=%S<n7@wA;3Q7eJB;bSSpRH~4fSX@#ic*VrZ6r7V2wtYcjQ4-k_HYRC1M0suXA!r'
    '5i#_&?-q*1T$&Y))Sz;6+x(}QbbQltuGGQz$Vhs%_852s3{WN3WXF!gV^wp@u<c5h9{g=7|V^iyF{WRMVfuUe}fR6vEm;vR=slxdoLNdGQ+InMWHI3LN'
    '3tq@TIHFYs=zYH|mMG@~Lc1N4cM=BA-4x&(0+^f`%D!ZX0@Aq&1M4WtBsr6reM{3M<R>BW7`!>o8RhiL#@ls#g#`<qqzBIE2V;0bq#?XME;h<J;5KC`j'
    'yoh7KFP473;@<$<HeAnk`Yf85+ZKvsj|CO;Y+4rUPrE|rfkp5v1ceqgT>XL;;Re)m><;vN5#|cC*n2!O+3CbW=ka|O_sK^%)=w~o9D}xsQ^SE?MG~Auc'
    'z=-}DZL`WoL(jE7Q;Yl3Voah1y?BmMbE-yO-uRqvE9MboW2?XQi(Xsr9v-{(M;w0JX*U#Ux}x~OE|&<yM@$#R1TvDh3A*{qH@r=qjh~{NYxp;c-KCkBS'
    'wo|y~*tEG>iZFtpWU0+}Q%43=6jg&;*1&70knfKXzlS$}SP`clvFiESo4$(V+vQp$p^(G~OV1cMcChuq1a6V2e<bu5RIOal5-;OCUjK4J@{U>3IbAY^s'
    '?==;B;T<Pw3Gby_w-BLpb_<PJy5C}>FFK#a!XCiL~<u6??*H3U=}Bm`>>XJa31#*BXe*TQg3ZdVMiDJa6+_UaD+`k2Sr8DISn(=-jU1#}z+&mFU1SoEd'
    '6)x-3T7UM$r&Wj)#utQD_Er=>*2_{9t0=8+W<|}@5B=^Ed;dm^66k~l@j2qsk5a$zvAcY%)=<pt=*825{NH$alUHd(MS%M15M?p5X11qaQD-m;^RQp)0'
    '7aOA~;79o2*)v!KCeZZUVL(eUS$sGNpswA~aozN`EV*0w5fg6RhlbbAW$U|J^sL7O-B(_jR9rn^5a9(=xRhNC%^dv`UKiK_xrpVk`FPc2cVA+-^e>rf`'
    'j;%U8H)<CW3Gr78U2lixyJ7@<R#7j{c(tx)SHdnAeP~s=-=tV9=0)Ywb|Bw|K^XeCSsH26|fsW&GFR_P@EiJed^~XHb=jGgIwsHXxQu3Z<;)YSq`pdm`'
    ';nqPvT+;s&f23c}cxf#Lo;u^LM09OroRPch65Or7KJDQj|v2dy7WM!_7(!EeD|GMrau8!31R^l=F0KG_=!r+009rba0KfR1Jj*+d>^U#;|DsC`%9pk_z'
    'TI1U|`<;Hj7s#AV?<gj}xSf)N6rNk)owC#w=)(T0U#1FXglY|P`sMs*Lker4;iYKplVQ^Y5{F2^BEu&6I6LKV2dqRswD=H3Y<b7hj?w9<sN+ns{j1l%!'
    '?wRkAPs)veK(tT|vh9>$71N5ME0jqfd-TB3G!qvg6fD2kn>3jB^L`_<}S1&0{DQd$C2@JNl`JzwbQ_7*4kDAkyLpPGbPXPJE(+Vy7RQQ2aFE0PtQ$`U7'
    '^`izg0ebD3x>+K$`Y?90rNhP;^hVC>bu&+ABi^5V{a%nWar6F+o!kyPxm!Qjt2B~&fai`X@*n|UR=s1p)mKJk$qa*wBequq2`Q9G)OVGxa+5XU{Q(^1q'
    '0GYGj|naoJiHV9JR~i>>$UF;%0qQrhVsVAl5#2V7-un|ICGR44b@fxp^6Qa_V{O(h{T;~3Dz<{8mAN-$%C-84ed<4l0n^9B(R57%JQv8K~|DDhBy>=kw'
    'yaZRuvcO#bVIoQ}O++{#+ujpeO)u_}9}(wq&f|pswm5N2Qk{!b-Gkm44B+9lTWRM8kZeprX_p{})h80|XQR000O8U`dKyR}9JPGb8{29fbe@E&u=kNp5'
    'sya&T;AcwbFLQ(s0!FLQEZFLQKna%C?~Z)9a`LvL<oX=hV(Z*pZWYID_nYi}dTb@q4tikiW~B(a>H*}U(EfU;JgB+d-85~-!A9Zx2LrbV{I_B6YhZc;O'
    '{LcocE1V|7dn*<4RLmWFsvW^`aNDu=fBmtuJ{tvys<UN<Fu1hzm%g!#G{V*$b*X7iyQ|CPA)T!!lJW0~2I2VI7@TY;8i{msIi~HZ1Wm7*M-d|k_Rf(fy'
    '+}v&FB|Pt;KM5c5)BCGJ7aS+UAlgjg<M5=U0=*sZ+exT9m}Nn8HXZFvlQd8@9_CM=+{(j;VyCtDYhu5<(-0fo9pOhn^zcj!{4@=NOzg+uRD`iWq8>*6c'
    'g|MDt00(&=_n9cke&vq@H62<n@Ji@&qNZ7%s&mh6(A>@ia1HfeiVKu816&wYoa=X_G)77L$Nna!}x@Li}iI;snk4pGOoh^lKsgfNH_f~sMeUqt=S|B2g'
    'uCL1cnv|@iYSxW8p(dA4r&rVR(ETr0{}<5e26~lzE~PAca{N!HWn+HA<2!03rh#n70zVAx1H=ss9?NY-iaF1`f2wz}BoTn6bTC6l6sC`HGMgj+0qDgpz'
    'UaTI~1}q*lF}q{&efjIo^;2m0}AKYE2thf{b*t?{4YcYX)T)x6^*ZTW){b*=gmB0Oed*1f~SU=a6$adH|Av5xVy84rRC=2gC}i8Pqb(s-3xkVN?~)-}a'
    '?tn20c#MbmAtmge1qkn<*57xa5INv{;0D)_3qS9+VJN&r+yi$|Is?KO;*K7&kK9TjZ2kzq@ONHW@H<@Ll>dW`evA;RXCCgzZg7IW}_A;*xlN?YJG!@>+'
    '&#G9dCcg0vo*nNbn94`@fLiWI5h@mTiK7OIn*yKm?lVz+@7!s0E*^^a&au^bO;a^zy0~m6%htJbE;FZpQ5u*fgHad_L3-)+oc_&UX7sar^zC3U^<buOU'
    '7FLPrKb8~64ylv4-aa#^x(4v^M<UtXRt3O=H1IVlO^MzI>F{99w@MMnmr4r%&U0bcv-7yeipe2CB!()GQ~%dYamznz}wS6NFs>lmj-W`1uVhhh39#=#P'
    '*PrvWprlsyQeJmbKB@Fa_<<qXm4kwL6;(p$4wra{=ue1;t#i*TKk-Pl8{uRUF@D4NKJq1A|&}&>$uUtCnnh1&f-Bf+UgXfu05F4Tgs^Faz+=ZlF-4e6h'
    ';Ou%+w0^Fr;p_<z6ur)pUmt5W_S?8#m-O9x;Fj>R+u(}ju!4ccIq<`x78Rfm74!UwqyPQzrDfdxV1HWV3g-;)g*Tvg(PG}VPkRD*dpzw7#!YvEk=R?lT'
    '~&MN_i)g#df1RA|F0X8%XGnDbxxB9KlmN-iNcrX%2!7&zk62t*68o@#jEbyZ!c^wQrY^o3JKsE&NaFT>E>0UJd4P=K;TtfRBCH_#n2I4^rgMx$s1HyqG'
    'PoS%z8kB(Yz_KukgnyJlRfP^xrgsl{+Ilk$uqt-C2AJY39^|W-m`-HYsYfVNmsITfFnw%+Q9ab^Vi-*5(W899qcrl<55@oe^%_idn!Khetu#&2Y6bh`0'
    '#P`INebQ!f&hoXBV#gAh4Ji5cH$goUWH}{Ra#X+o*_vV6E9VQ663qC;3$j(|0FQRsu^IIYie!>rZo-yNU!Io&Fu}+^qQ6H9t!NbHzp;8g?L=Xn#TrZzs'
    'fcgx%YB2Ob4?FP#Cf?4G4w7;$q&hL?G{Iy?S~%s)qgH5F1|AtFsxs_RlhEY6|iSVg{{%H4YKNF_AC}IHU$Z({KtSCD|kb#{L;R97MBWpj%90s7ZoLg-I'
    '}hfDDW>td$sOg@3Gti1Ln$pYVof=|B*NS%g~9f9->?NP#rRplpY1YE4#I_h9Av!1qVMcJ<c6LCrMv&%7|B|5tORP{wpWM)Fd%;?=@K7RYtZ3>Te5Q}P<'
    '-MrsmR=PxaNtqOU7l}~7`JVI%7XtK4HGG3lr8RhAbsk?3Ft_gSeb3-j6HA{OX15)f&_s27{K)u+lEzmAfI+Z$kUwmMq6H>USCR>{wfyMzQ1_TE5B&^6V'
    'i9wT|fobvMEQALQpf=am)5K8BzmX;J7RZDE^^qnsgq!p;8;pXnPm1_iK#DdS!TkHs7lQ_r26E`oY#|ZdXoxlI;%GJ%Ni+nnr~RbU?X|XSU5rf*Say6~W'
    '=ALyB(doXjTN^$0F49~jcr2})-nhbIGN!Q*$fz6f{GG)AJ?=tM?UO!5E-5N(JV0iJbGX|daJTtm`SkHAx*?OjOuPANfh|;?NO6z8g1w{;!KSQPs2=lpq'
    '7Fz#cU{u7IjRT3CgHBeyof(cIe6&_X>u(mSfhj|0?Ja%lc_R6oUVWf3i-Rnu6(I*C|){jlFKi1DytbGX2S@Bs@M-Eh*!pk!u9BwTGE$G3}ST2=L2avjh'
    '*@Lv6f>&~>l9g=&W<*DcRBNXU|#`7?`KQyO-xv9hF-jDs?i+)Yic!<<+uqht?C<+ikDm_?@z(ogw#wBCqWoc5;vbe4%VYY1o|+nv2uuU`=`(oXAHMKnZ'
    'Zr@PgD+-_}ET<1kC3YJ&ffyja&h84STCSU<;p2?++lX-5qCb3*=`OszYPVjn*%!~yp+?N}E7ATltcWgHb5A25U!Q#reNVb9~V9&~B-&Sk8)o)dx8RAvd'
    'eZRlE)x`Ip-__D5f>`6zc+oH5XRC67I=w<k9t8ZcumiMfO2iP@Xi><Knw&UxHVD&0vvnPRYH&AoK@!zq2D5n8r8Jo^jEdX9458kB=c7*dS*KFZ4PpZXM'
    'Kxe*yau`|ut*F61?lUxcDkQ{@aY=R4XTWWjr54t0}>&jJUyt+CZZzdR*x+}TYl`LA;T`D1T(rDB<autN5daJKv3n0ry+skfr3?N-VuX=SpgUZ+`?(`Ds'
    'oW>L-c9kYR;4AvqEqUjCJa(5CN_Qg4$?BqXbHWtqi~=Lr((e3S%;YX@IsHexok&xSc)*U@<<KDtaF#=>&R26F3afkIGg76p3LXI^8}rg_Ec~9B7lc;Mo'
    'ZO1&4De&Voqa3C(E6^ODU)iXa|&;_$pIB%`K7dCdgP@0rlNhD!}#!Yr`7`_RzIRFgF_I}=(9YMqHfpRaL>WYw6ckXDenHsDdM&@aUexU4aud2y$-vzCl'
    'C#GI5%$fo?|NJ`cN8I^lkzOELnp|aIuN_oD9y4zc#x4+#IJMF!_cISzB+ye?W_j|oor!V@wR;yAs7Z&;Ui`UDp3>GN)r3q)hm!XxEQx$9=c@?`PaSzxt'
    'QF51!!ihp_u%0F<EyNi`(@cPtFE6=%dKx8W?0f@y1PmDf9|^sIt);;DI7m;>%?-)*Jq_~6M+S(L+nQxi0G3cPLF7l+mNbZTe=$%Hra~hfa;09y&|jUpj'
    '*`JET$M@UnNbWJb%P>%Z2K{0!c@b|$-nAK4(kRqnVWIHqZxGj7<|BNwCkTyFamH?1~Usy(ymA+aj?@lh!0@zw8wDU3K7<6Wb`NRwWzl!X*}gni-Sj~`e'
    'E*&+%$MIt;<>EYJ0Ii0hYtlFx!Ub)DQd#K5G6G%aboB=0G!%tSs6+-7YQ!ZQ%3A-qeSQo9^HUIaZbzQlnN%rx5G_e{k%BUyVY9o&#f0TCv!2B^M+jrEF'
    'Lw5tMEko`fhGJ9?u^WU{=90HfWYIbvdER}8WxUvRuqos!3pRV}vFI2tX%0jaE<j|&G((H#U(hCNc0$XFPQkYIFbuz*DdC<zH;WaWE3;Se5_zfuvvjbz-'
    'z#i(Flj(i<qv?IpWu8oGcR>a5(5|JI~%*NoQaWRIwT4&$mm*80M`Nu&UrX0*^6;w8|5^8^w+;%hOtOsxGWS}xNTO|(Y-Ip4(#HbJsjp7bdcusNBVBnH?'
    '_+>(MvMDB2ZWCl#q~M^EZAn}FLh9)XHCCxtOy~+fb2h@?rdffX+qi`Y|Hr^~j;|`ulJwO8fkz6jwt{S6w$PnasN8`!1~GVr<9YFlC-udv19Xt$SrmaoW'
    '`ucp!8^lI@r;5jZyFJ58FwIOQ0<I)mIG$`@N3d}xH*n7_f9MbV~B*_aC?W4MpMl@j!3)YzY49(pU2^wV92;f!UwzejqbM&(X{LS!|WNDjDepH(TPJ3j;'
    'S_UlCVkjA;AetwBAj`00c}XJAJmkV5_>POo`ePaBK_LA`eE}lyw;!skx1KMj>d>_+`Y3<sMB2mVM3I{71SG?*!GFhp){I1@@+slQw`Px%v!41An5!=xs'
    'xREy)ultvrrKx#?TcJ2vWBBcDcUtsxfm<FLM@nB`~bph9U`{aRI!9(8GH%iC5Jq}yCtLB8V(EDrTD9aUF)8n`q|C0bMrnG*3X*bw5|GC<gH<v|rNqJ|A'
    'jIngax3#o2OOv4g6d&@z)f^wf}<E%jvweGdXlf#ZbChtW*fe8Z-jC|RcU|&VYL00oPX%jF<JVPH5iAqBlmH^!WUKhaRL6A{gw7uJZdI<A+$TN2M@hq5u'
    'sovyqNGA~Ej@aTj0a0h|B53m!z*~ZPk^DS<BsQBJ^y>gSNB&U|MF2#H!7=U`U<k9*dgf$+fJz&r;SpE}B$l_LWN^yx>QI$Bs50UpV@W7y2{;%evv|ttL'
    '5T%=Dv#=z7u1DO(BBd~HOZTRC#*Nz&{-L7h_6KrNVdHJ<C^o>Hs&#RRlpU}bbyC4O;DDxa`$z-o1)tQW@+F@QPm8zQ^R_185!YeCW!af#0N5<#<>(uQO'
    'O{qoZMot<9CGpx}ELk;(vZ2p0@Y;-QIJd{6#llXIaMhCjPx;7KxX(UmY)SoY5o1@RV(_?wR%yaer<v*KB*~@WK)hlXKE2<vtfuSm)WSE8#1;Q!M*?XYt'
    '_XF4Z`%v&a!z;&gFXXo=%xJ6(5ksWgR_OQj!s`PgpfPGRrx6aW~xKEjW|wU5HVE5c}d&pVsS$pE=QC+Kbt){Xos)#KOcS;4@0Yd@0x0Q-;q5LE3VvgX%'
    '%M^YNkcG>eOQJqI;?JZZ|-o~eTCyo;SiG<LqFSsc526b!h`|yBBkuFlphNpB_7e_cgjxe1Z;dnVhxjCv4_I7MPN4SoTa6FykFu)B9@OJ1g>G9Ct@7(LL'
    '-5nwK!84d7%+A4ue60)g<x=VH$!S!{a$mynv2(jjw<rG9aC+oW$?J)0hOc9=SjG@<;pEUBO~HXtF3&AI9T`I1zk|bbb06lbfbm}|dN;UagZRRW>#=<9V'
    'H);`)63Unx_h+>`mHX2|Gde5&SB)WoBYQ`Kk&p>v)>e(-A=#R?zDP)w`&3>3b(`6Mw(>})I(#<H>98ENUnOE8_))rH9(^BnYNr%P^<`TFB>o;^%Z!cy~'
    'PIUz&bzUh^u~7CVTp=hA3{09mXcy9qz16TSkXf>7dqy6)c81K?8Jd5l6oYg+ZDM<QB;hqi`6sPvV4}7vd4<2VycniPR!#LHFE_(-k$6PnF#3*==rq)b2'
    'c~5W}rS0X&eYMk_2Xd;Mm=B|hH2di#Tp*uMNb(SQ2I&%`I~tBc<U4J7v4$TEcTG}df8%%;3=1kZ~@qQ`Pq@$!#5PeteR-|IXPJ69Kf-4@kPE`L{SUtRn'
    '~yVek!S8qQXix@mu5q<IVnK%irE`A2??dA7laddU@SCnrlKL7Ocha$fGEEcaup_pF1{UQE)@h@U)L(#QqXaL0{9NS5h9QhIOwHbkLg_8%SNd7Hp9fL>h'
    'p8&(|-)EJ;M;q9$&Ug_}H}UW&c_VvZAaM=|q#-~S0uM9*CRE}+7VT{9ebnBq5HcTzv^@oNip8e@A+tjkBb>2b>v8*AmHau+W9#Gn<~BSeD2kIO<_Dx_B'
    'w@jH)0p-u)-q(r6p1Nm%i<!p)Iedqm#+53Y`2!Slx`rUYiVT!138J7Y=S4wb*9P5NfbOarAx1gjP<20eD^ZX_zlfaJN^LGGhpnK;E9q3dwJbfNc5ogET'
    'JHvkQoizGQ%+$b8rf2AVUB<NM|u0pB11`JEh>PdG0xrPI90#UUG*a_KzY08~0RY1Ke;)%$ZYY2c0njIS)8Dic$j8kOZ1{M#r=1jI#BDH-l)Fp${*&tfk'
    'XzOAbLC&)PCn)HY1Krl><7RdYm=U$-Hg8kB-&`N)d!Oh!cJ3WXut+0v^{wh2S$%m>j8;(~<TW=w^*>RnyDcKU>_m^c*Dm0R2WU-QIHv(tRi>NUjUR)6!'
    'U=wDs@7!;y-+P!-FADg1p+r3?*lt0W1yqj)d4!+DQSIkK!ED2UbF9)_9v0T%+NL<?E7ko?xp>fUA#!Mx-;8HQ51Ly91#agName`o2Xw8>Ej}l8?fE{^O'
    '&on*D#XkzBVtCZ!-BPHh;&Wyh?Vr(zsVpb$+9w@7g+(^bI*C#!t9c{F0X1j><|F^%nd!9fLi&8Kg0rkzTBv5^J)4QkA|Fd$P4_>~4}1-9OC2y*%^4y{j'
    'u#~-)%%R72BR;2?u)_YzX3NASk_w`b@A%*vqX%qF8(GIBSHy`6$lN0$iw=(Z=7MVQp}IQCoy=(2S<@-C<v64ZgVU@=eR+qF}XTrrE{w2>WYyNPUEf>rY'
    't3vt}$Co4z4-{t%y0*@+^0pwYzX?$%KA;=S;UW*S+Aj0u39}zcBBbV{D*FM`4iq>0opws(cgxHE0}A$~7Jvun)wb+iy0yl~CqCEcw&?lnku<Tu<}ChLX'
    'cADjb(Lwmc1;r@_uYS0JKfCS#1BILz`Vljv;E<g+|6q;;8&jb{tar5Qu-T)q9TeE`ef6+4&TQ{Z+Ja5H#gmwzVuy)Iy0@XH>z;eWsU=bCu%p=j>+yAK|'
    '>x3>j&qn})Uw<`eewYC6%_W-F|J@Dp&F~KkF@Yg}jAxVg3rHv4Y{x3~1N2>zpzq8fsZLz0d|5r?aEGcA}XuIP&vg(@;9z3A23mki)IzXh4`_G|=M`ewp'
    'lFK2z`_e=V+V`;kb4_oh;uJB~iK(dcJUB-x97!rUm6kVU{4#oR8(`_Kxk`ZppDoI>TobPKTsIS&D4N9z46sqLsB~FH!?H4VN0e4?bO|~~S?_fx13zDnM'
    'tM62zq})EZ!4JkVT3DC!iM$YW}>9Tb2k(hwT$H+C+U7W-^YVijW(bf)9hB1$6*mC+b3hId6RW(WjQ95`>+?IPAgP7w3wLNYd(`cz<5Sy-@piA#vi8*vE'
    'EElk<HRm+??V(E6-?F>ahW$@ZH!<hnEA*Gyg0hG|jmhttVq%I*2=oi&~C!P~M;3<a9NO+p2lGv+P~HG_QK`Dzui7*6V~EZT{r0uCk%(2{{FMM8v3MIiF'
    'n12^q5SR$<9?uMknRbdG~twGbI)av&?0k@3n2jOiB!95ol|I&e8vdAm{!@{~}@v$xC7g^rBn8rA@>`HHmXc&u=&^akvgY|9J%TZMQJwPC9OkDr=TT|%D'
    '&rHdq#BXfHM98BT4oEqU~H|T87ww>Bi5{ND!J0rJ6j;LM`QR#`eOT#Sa1flYx@@Sk{wBYz$H-r+W$iP)ArgbgGbJc&#f+p<2<uQ|&+Zfxs{LhB?{7)`_'
    'C?=z;iysXH{QGC27+k&m(M*gke-e+x;Fq7txE_#w<Y$5R(oh3)4e6Xb2Ub+dR+T03GSoHqh4~T(vB}rY(1CVyn?fGCkIvMF^en%Y!PuSEo!`_r+q$zrD'
    '&`pb$H%mXVv(zla|Ca~Y?|epdB>cMOPlIes<5j?Rr-OU66Xq4tX|_+%*zVcD7vn8NNA7LI#PZcTuuIPaO}^b>0Z83XFyN+u9wgi4JLAxZ+7@xqzw@$(('
    'M{HgAue9sEk7iu3mgr{4pMJgBoQ-=X;B*F4?lHLnr|+=PqQ;FKStKK;7t6HQU_Vdw#gx+-Pm<E)9b034(?`z%W{OzrVZRKip}yJA6hD{y1!R;MrYB>vf'
    '+lVu!jWW7PrJP9J#>?)>aDH=njUi)W}XyhjTNk;1gPP?+A~lo)N6Q1bQjdd2l(cP{_D4Zi9ZKfAj4Tku!=S8u=HmCo$b?&WtoqEG)`>$_sjf9&Ii&JV;'
    'VS8spP7yU1OwsITqR4i~$4UR7LPaQUVb#Cf1Re&q%16oH*d|5+Py)&2AE;GMI_c;!2uFl<~*w&iT=lYjAw=3p^FZFL1yI#t@T;O+c$k;{EF7#H9mt(Gy'
    '?Y`xETSX*V#7RYTv}{LdZm?2jMVG`#RfIGksBoW?_f#Soh9w*K0rBSz6~gMWU&Fx&);&oD`7s}jF8>{xngTHUo_Ga6LIu?Zmp`BjLyV)Tl;=>t{l>-r@'
    'x*rXH=m2`ZgY#{i+V#C^bY9|ika1J*K{PK`A_}mDBrpm!H-=zM=067;Mhq}D&AOtW$bJtb2rG{HsBo}C%5v2?)QMfFmLn}!~gjuDNDlAx-lm-O*=OEO%'
    'SOJPQQ3`po$ssX|wD%z9H-zLyVW6agWOR0_-TmuTJJ*Va+UtmjHOJkagicF(Zls8VENU0f?*XTm1M;#iy++hE#xBA@<4aC<164l1O9b<?KiucfLu)xr`'
    '~!0m$nD&`#WDNDkIxz`uCq6s8G6XFkRDj7W6(O&fgH)q%^!3zDeV@*9$j$c~x^49U2d%6x}=&hG3wCTU$%3q`0ZouV(snaje;mU+ggiWL{uVPIHFPVbF'
    't`e3${BPg`k`SpG_{&h&gB*%p$S%%U0d*Q6hxhe@8n|5_^_0mOK*z^eF42;gEzDsDqo(JXgqw^J_>$VF2`=<2Qc&87Zy#Ic!Bs@rkUW5mR&>?FLrBwjy'
    'c@^V|qq5PgI`w3l0qWD61nliDK<U}MD3;09exVDq16hQusfB+^lpO0uOw|T0XX(oWBYfbHmDjrkUecB7`N}QeB?lgvb?zFL!f|ov!+KG-0>3h3b#NDy1'
    'GwNXL%y&KflCR(S%_y|T6l)D#xQ;}7$xGpb1k5Aj4~-ygYgs!`<xq{d<o+(Q~b2`zbkIqy!_ow@$~Y$JMh<^b^tHE{eD|KX<uFZtLQx0e}4Ig9kD^#dz'
    '-)f=Q|{RG^1#b^*0JamLn)bQ512@kT<s%<sv|voGw^(rmT=js5jMdCd5sJ<1rnbz|(Mi`5nUnA|xx3l#&F-5;!}gyKxL=IEgR|I8w?4Zi~8fvkQ<UJ}D'
    '$qe~aYtYtMO}BZDx4)m$B8?XfzLLrL?BPAzlSvyyKFl7~?&-f@gFaM=X(_sHVr`9WxazpCshY+I*G37KAiu6|5QF(*RV{KbiM`F#%R0F8T5?R8Mh+9$K'
    '_%hE?vREoJ7_*EVA;S}dqSiTZAXFA_!>Vg9$tn@as4T^QO!7L7cdlpE$qxJ~%{-xxo<4d)J)pwD_w_xVfgeW6oU-P>7mSrA-c|{^dEBPt7I3nN1FU|0K'
    'Y~nU89Mklx5>N{$LO-UkGD#bN9H(anHNQPQ`>Lo>C>6Re3BiR!9!@jM&Yq;nY+{fzmUsBd>jckNO10EV$u^b|xkHjjX<0<)uU+chqIv{OjYjZ=qn!xb)'
    'y}bv+I1jRq73tHyJ9<dw)CET<L2^<I<*dE<YPu2a&G3A9GW^4G{|@sk$B<?R0+d}K6>GWl*(n7@3_A8js0qb_@oFnapRS+{)*88F<joTSacMw+rYub@#'
    '&6FU>;$;jgs{_GrAYs48Rt?WRN3H&7!<(zM;F!89tX8_-5ukF$=4hkiJke%!q8xU6eIFx*QsJB8KJ35%|V4llb}6+D@~7*nhs;lF~(`_)<^2Oi%w*r@3'
    'kiyb4Vn6qjk0s%kcg!fCZq2lpP26`mr2r=_2T$gu*KsV#{OOER!GKI3|dNxdJI@3$CZ&sBJ*+dt&<3bm4avjsep_Z{vwd;OhO2lvw?9UP9{!mGHZV;#>'
    'RCIe-wx9Z?oxA)N|G~epE9q99$U#bIndLwWA9tyho8GuuH1LTq&8SdbPJ_%CU+kdS7qK%fyfhVtQ&WeQ8%DBF8vgDz$JxwxEoHt)a?~>-0%=>NFb`!2$'
    ')1>5?-6Yt(yEn+Jw;H53r9v`y=Xl}H-h%Er`#T#XrbSlDD>QIJ<`YV|r#o%i@f3$u7au&j%Z$lU(PGg1r>c`%G}zqee$py!@WX}8-I_bOb}i$N*>fS_S'
    '2A1kTXt@#sq-(#YD2NTBkC+2_a&(_wBik^TWrMUg^fce7Oku=A4^c?chM;W;lPYyND$j(Bp??s9>=TcsJ65JY@7<$`2nQ?K#O)2YLt}J3~2TK`>QKUc3'
    'c(ET97-Ohb3fZdGRuz&phX+b}JPUR1L|g(e$n6sFW0l)owpg2ik50O5edfBnG7Y5*KpRZg%^IC!S%<hQ6=^PXoF6lW!z>)^)J@f{()Y1?VGMczK7uG!e'
    'hGl2^&UtD=ym{AiZ>4Xx^8zFG{yvI{SNc!?>-`#_D6QOqHo#&5;%oy*$aPQtia`K`E8a|law=V9!JaXX&OrgB3ZC{@Zd<G7hsFF3&~`qN<8^Iy9+jYx!'
    'fvy3agCsiJqbkev|b+sFiwFC57ubqs*bon)KC{Fk9EB8#DgapXI`_K*1A6@<!zZc+-MRs-ZshtP$`KK6AJ_@hi{`VAq;Nj(~i@(PR^FQIynal4dVsLfw'
    'Pd-MQSIi7`AH0byxM|AVb>7wuF5EAk9@9s&%G98(vhHz7-JpAF0GfbBNdiNDFWmxD$gEjekbuLjFT0OJmMFQAL%t~<`m{D;w9GlZ7}0{7loc)U9G{beG'
    'wha=n6~T-Vb+46w0Y<18rz)N#qk=P(hJB;(KZ*PaqYUK+Wnf+qEArK<!Og_C|%#{<0RYPZ1iRlVXbVXO2Tf+%@Q%VE>RN}@Qcs?<nnu%g7%YL(RqqVXa'
    '^1Pgg*Si%XxNn@mB*ez5HoB(&wH}<%0duKq$q-D;)lP``MXz1GPQ{0UKjN%ryPt=T{eh2S0byWH=*)QJ5U9znr8tbB0#RQp+SW_$O(pNB8aIb2B@vxIU'
    'mpAyK=SEhg*Pk69<Kl;)7lR~BO#{&qki_c9NnSs?tL{=O34sls$DyS9zDSy*x2A~|hd#8FmDj<J1YA*n(>eQH3dd45`(k1FY#%j^%@9Gy-4EQ4yT&CWv'
    '*Si1aMM7}!fsq}G}aclZY{zUkvNjTIW;v9!>P{F}En#Ei<7~%)S@^9Lx+tITDKt#HLpWJ78mMR(Z$qu=T<z7oyp1)oKp;~VMEMbB=&6kxHKekz60jGO~'
    '>*1_R<zx)i%&WWRR=Gv@%K0T({&ZRUlU83m<b*SM98(fspqIslxAK@U_f)*1rk-EqrxLu3A?q<MK#XnygIoMcpU7E&Wl7?OASHMPU_z=WpidrICjcbsc'
    'iWV5EbzMgK@d4|V&0759&4AIEPUwTrt)RoKUEgDE(gT2g69Hb`S{BL<S-_Pd?Q#q$**=Szw=R1s;_*s!LjuPG-rpngp*ptWXJYm;*X<cGr9@3I6_sxOz'
    'd<umArDWVrjjSskVfO8`f?kQ;s(lQF_PXUGgQ<Z=~&e`T4eWb$)E!y6hZpIkzq>CERiS=O~ux4S9x!Pg*v_NPnKi_#TD4`$T@2l|T69+_C4W4+9M4hjo'
    'T|o>oTps>t(U`G*P1Zn;$I=YQjxus$oH*MpVwaP#E=Y-OR!x6|I$N|4_!z<J{y+_k`}(z%SQx_l*|*|{!Nq|C-5MK@6Q`<e621u$lqo?;>ob>tb@xhmm'
    '47YZ{l6B%8`kPlLYa&CT)?6Sn)uQ#^iT(-I>&_hS#W(dR>T6kg?s%P|l(j+<!^2B+{f5~%(k!22>eg&g702jfN5Y<ftVq<^8H&DvU)8doa+2xOcQBcIX'
    '#1+g7->&Uk6NTT88cf^xKD*n#ue=AFJ1AaLvFMH3119R1MoTRkuMe4Wo{3q-4V$jmyU~SPPes`sIQFHd@W$kV_33Cc!~*3G%uk2j=^kq<7vIRR#>SnSJ'
    ')8?rzphJAt*<}G`6lYt*UfKL$qR0a=Z5B1hLg@!xW(roZg_Vp^W5O+UA`WX`^54n24;=wE5Psmr2_GlUv>)0WBcmukIuvtv;=?uVw7CH{l!3x@s`EW<q'
    'u+U8sa++ZGQgg=ikGy=IH9}PbUD8t}gxn?^}BN4`J!I4;J1kTlglzH6<6_uWAU0b!U{~{^;uBhZ7M2nPM=SUA_H`Zj$^XadLI>(-4nHnR6xQvJ{K(xX7'
    'EtPtWF9q@?~$P=nf|ny*kolKPf{JPTNMP3-Fb2T)4^0u%!j000080ANXqUEJ^1Relrz0OeEw06PEx00000000000HlEc0000<ZggdGaBO9GUrj|*UqVG'
    'MVQ_FSVQ^_Lb}=tyZe(z8X>N3LFJxhJXku?+a%6LKa%Ev{X>MmOaCuNm0Rj{Q6aWAK2moM7id~mCe@{pl0013a001=r0000000000005+c*AxH%Np5sy'
    'a&T;AcwbFLQ(r<wFJW+SFJW+LFLp66Wo~3}Z)t9Hb1!XgWMyn)Z*FF3XLBxac~DCM0u%!j000080ANXqUCGY`^AH070Kf+T04)Fj00000000000HlF(E'
    'dT&XZggdGaBO9GUrj|*UqVGMVQ_FSb7gXNX=7z`FJ)tHUw3bEYi4Y3cP?;wP)h*<6ay3h000O8U`dKyjL$b|76JeOsRjT5DgXcg0000000000q=C&a00'
    '2pDbY*gIY-M;~O+`~*Mnx}ka$_%HaA_}XZ)9a`V{dL|X=g!jX)bDWP)h*<6ay3h000O8U`dKy?(7hi0Sf>Cq#ghOH2?qr0000000000q=73l002pDbY*'
    'gIY-M;~O+`~*Mnx}ka$_%JZ*6dIZe?zCb1!6Jb7*33VRB?IMMF+QVRB?HYIAr{O928D0~7!N00;nJNs3)wkcZa6FaQ8mz5oCy00000000000001_fqy;'
    '#07-6iWpZ$AWq4mrMN?l!MK5!5V=r)FXJvCQLT_zDZ*FF3XD(`Ucu-3L0u%!j000080ANXqT~`dr>oX((03C$@04@Lk00000000000HlG2ZvX&EZggdG'
    'aBO9GUrj|*Uq(eQb8=%Zb98TVWiL%{WMynaZ*FF3XH#@<a%C=Rb5KhK1^@s600#gE0F(j%00oo)0000'
)

def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def locations():
    be=Path.cwd().resolve()
    if be.name!='Interplex_MES_BE':
        raise RuntimeError('Run from Interplex_MES_BE CWD; got '+str(be))
    root=be.parent
    fe=root/'Interplex_MES_FE'
    if not fe.is_dir() or not be.is_dir():
        raise RuntimeError('Sibling FE and BE repos required')
    return root,fe,be

def target(root: Path, rel: str) -> Path:
    if rel not in TARGETS: raise RuntimeError('Unreviewed path: '+rel)
    dst=root/rel
    if not dst.resolve().is_relative_to(root.resolve()):
        raise RuntimeError('Unsafe path: '+rel)
    path=root
    for part in Path(rel).parts:
        path=path/part
        if path.is_symlink(): raise RuntimeError('Symlink blocked: '+str(path))
    return dst

def payload_data():
    raw=base64.b85decode(''.join(PAYLOAD_B85).encode('ascii'))
    out={}
    with zipfile.ZipFile(BytesIO(raw)) as z:
        for name in z.namelist():
            if name not in TARGETS: raise RuntimeError('Unexpected payload path '+name)
            body=z.read(name)
            if sha(body)!=TARGETS[name]: raise RuntimeError('Payload hash mismatch '+name)
            out[name]=body
    if set(out)!=set(TARGETS):raise RuntimeError('Incomplete payload')
    return out

def status(root:Path):
    state={}
    for rel in TARGETS:
        dest=target(root,rel)
        actual=sha(dest.read_bytes()) if dest.is_file() else None
        if actual==TARGETS[rel]:value='ALREADY_UPDATED'
        elif actual==V02_HASHES[rel]:value='V02_MATCH'
        elif actual is None and BASELINES[rel] is None:value='NEW_FILE_ABSENT'
        elif actual==BASELINES[rel]:value='BASELINE_MATCH'
        elif actual is None:value='MISSING_BASELINE_FILE'
        else:value='SOURCE_DRIFT_OR_UNKNOWN'
        state[rel]=value
    return state

def scan(root:Path):
    state=status(root)
    print(f'[IPTH BOM SYNC] v{VERSION} | NO DATABASE ACCESS | STAGING FIRST')
    print('[INVARIANT] dbo.IPTH_BOM_Change_Queue not touched by manual SYNC. log_cleaner.py not targeted.')
    for rel,value in state.items():print(f'  [{value:24}] {rel}')
    print('[SUMMARY]',dict(Counter(state.values())))
    if any(v in ('SOURCE_DRIFT_OR_UNKNOWN','MISSING_BASELINE_FILE') for v in state.values()):
        print('[BLOCKED] Unknown source. Do not apply; collect current source and rebase.')
    return state

def atomic_write(path:Path,body:bytes):
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,temp=tempfile.mkstemp(prefix='.ipth-bomsync-',dir=str(path.parent))
    try:
        with os.fdopen(fd,'wb') as output:
            output.write(body);output.flush();os.fsync(output.fileno())
        os.replace(temp,path)
    finally:
        if os.path.exists(temp):os.unlink(temp)

def apply(root:Path,fe:Path):
    states=scan(root)
    if all(s=='ALREADY_UPDATED' for s in states.values()):
        print('[NOOP] Already applied');return
    allowed={'BASELINE_MATCH','V02_MATCH','NEW_FILE_ABSENT','ALREADY_UPDATED'}
    if not set(states.values()).issubset(allowed):
        raise RuntimeError('ABORT: one or more source files are unknown')
    changes=[f for f,s in states.items() if s!='ALREADY_UPDATED']
    data=payload_data()
    bdir=fe/'.ipth_updater_backups'/('BOMSyncReview_v03_'+datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f'))
    bdir.mkdir(parents=True,exist_ok=False)
    was={}
    for rel in changes:
        dst=target(root,rel)
        was[rel]=dst.is_file()
        if was[rel]:
            old=bdir/rel;old.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(dst,old)
    (bdir/'manifest.json').write_text(json.dumps({'version':VERSION,'original':BASELINES,'previous':V02_HASHES,'updated':TARGETS,'states':states,'existed':was},indent=2),encoding='utf-8')
    done=[]
    try:
        for rel in changes:
            atomic_write(target(root,rel),data[rel]);done.append(rel)
        if any(s!='ALREADY_UPDATED' for s in status(root).values()):
            raise RuntimeError('Post-apply verification failed')
    except Exception:
        for rel in reversed(done):
            dst=target(root,rel)
            if was[rel]:atomic_write(dst,(bdir/rel).read_bytes())
            elif dst.exists():dst.unlink()
        print('[ROLLBACK] Files written were restored from backup')
        raise
    print('[APPLIED] Upgraded',len(changes),'files; backup:',bdir)
    print('[WARNING] Offline checks passed; SQL Server and UI integration staging tests are still needed')

def main():
    cli=argparse.ArgumentParser(description=__doc__)
    group=cli.add_mutually_exclusive_group(required=True)
    group.add_argument('--scan',action='store_true')
    group.add_argument('--apply',action='store_true')
    group.add_argument('--verify',action='store_true')
    cli.add_argument('--accept-reviewed-candidate',action='store_true')
    args=cli.parse_args()
    try:
        root,fe,_=locations()
        if args.scan:
            return 0 if set(scan(root).values()).issubset({'BASELINE_MATCH','V02_MATCH','NEW_FILE_ABSENT','ALREADY_UPDATED'}) else 2
        if args.verify:
            states=scan(root)
            if all(x=='ALREADY_UPDATED' for x in states.values()):
                print('[VERIFY] PASS');return 0
            print('[VERIFY] FAIL');return 3
        if not args.accept_reviewed_candidate:
            raise RuntimeError('Apply on staging only; add --accept-reviewed-candidate after reviewing the diff')
        apply(root,fe)
        return 0
    except Exception as err:
        print('[ERROR]',err,file=sys.stderr);return 4

if __name__=='__main__':raise SystemExit(main())
