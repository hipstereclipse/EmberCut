#pragma once
#include "frame.hpp"
#include <cmath>

namespace scenery {

constexpr int firstWideRoom = 55;
constexpr int lastScene = 76;
constexpr bool hasWindows(int scene) {
    return scene == 4 || (scene >= 15 && scene <= 48) || (scene >= firstWideRoom && scene <= lastScene);
}

// Reject interior silhouettes finer than the geometric outlines. Only sample
// the original still here, never the luminosity of the replacement view.
inline bool glassDetail(int scene, float x, float y, Pixel p) {
    x *= scene >= firstWideRoom ? 1672 : 1600;
    y *= scene >= firstWideRoom ? 941 : 900;
    switch (scene) {
    case 4: // holly sprigs
        if (x>971 && x<1009 && y>412) return p.b>p.r+13;
        break;
    case 15: // soft wool picked up cool rim light from the original snow
        if (x>1320 && y>438) return p.b>p.r+(y<447 ? 0 : 4);
        break;
    case 19: // the upholstery around the opening below the right arm
        if (x>500 && x<712 && y>(x<539 ? 577 : 587+.0007f*(x-650)*(x-650)))
            return p.b>p.r+2;
        break;
    case 21: // four catches on the crossbars
        if (y>234 && y<240) return p.b>p.r+15;
        break;
    case 25: // trefoils carved in the head of the Gothic arch
        if (y<228) return p.b>118;
        break;
    case 26: // Preserve brass highlights, the curtain fringe and carved arch.
        if (y<230) return (p.b>p.g+15 && p.b>65) || p.b>180;
        if (y<452) return p.b>p.g+22 && p.b>101;
        if (x>377 || x<172) return p.b>p.g+5 && p.b>43;
        break;
    case 27: // keep the bright rim on the chair as well as its warm leather
        if (x<368 && y>504 && y<630) return p.g>=p.r && !(x>260 && y<529 && p.r>171);
        break;
    case 28: // the tips of the bouquet rise above the right sill
        if (x>1224 && x<1307 && y>586) return p.b>42;
        break;
    case 31: // the stem, pull and shade of the banker's lamp
        if (x>229 && x<417 && y>322 && y<391) {
            if (y<331 && (x<314 || x>330)) return true;
            if (y<340 && (x<261 || x>383)) return true;
            if (x<258 && y>369 && y<385) return x<238+.23f*(383-y);
            return p.b>p.r+8 && p.b>78;
        }
        if (x>265 && x<304 && y>389 && y<413)
            return (x<272 || x>287) && p.b>p.r+5;
        break;
    case 32: // desk lamp, model trees and potted plant
        if (x>1420 && y>269 && y<348) return p.b>p.r+5 && p.b>88;
        if (y>=348 && x>1567 && x<1590) return p.b>p.r && p.b>69;
        if (x>1170 && x<1221 && y>403) return p.b>p.r;
        if (x>542 && x<697 && y>382) return p.b>p.r*.84f;
        break;
    case 33: // curtain, brass latch and hanging lamp
        if (x<200 || (x>458 && x<485 && y>328 && y<355) || (x>562 && y<279))
            return p.b>p.r+3 && p.b>23;
        break;
    case 35: // conserve the iron filigree and indoor palms
        if (x<1008) {
            if (y>263 && y<438 && p.r>p.g+9) return false;
            if (x>950 && y>420) return p.b>22 && p.g>47;
            return p.b>39 && p.g>64;
        }
        if (x>1540) return p.b>51 && p.g>70;
        if (y<218-.10f*(x-1027)) return p.b>61 && p.g>89;
        if (x>1496 && y>447 && y<502) return p.b>60;
        break;
    case 36: // hinge bosses and blanket
        if (y>191 && y<219 && (x<516 || x>735)) return p.b>93;
        if (x<592 && y>458) return p.b>57;
        break;
    case 41: // piano lid below the left casement
        if (x<405 && y>410) return p.b>64;
        break;
    case 42: // brass return lever above the carriage
        if (x>1425 && x<1448 && y>359 && y<379) return p.g<108;
        break;
    case 43: // rough stone along the arch
        if (y<256) return p.b>157 && p.b>p.r;
        break;
    case 55: // Palm leaves grazing the right side of the picture window.
        if (x>1202 && y>498 && y<587) return p.b>p.g-6;
        break;
    case 58: // Lake visible between the spindles of the outer balustrade.
        if (y>570) return p.b>p.r+8;
        break;
    case 59: // Mezzanine rail, foreground lamp and hydrangeas.
        if (x>740) return p.b>p.r+16 && p.b>45;
        if (x<345 && y>448 && y<514) return p.b>p.r+5;
        if (x>423 && x<506 && y>562) return p.b>p.r+3;
        break;
    case 61: // Shade on the outer porch and the tips of the potted agave.
        if ((x<200 && y<385) || (x>1490 && y<375)) return p.b>p.r-10 && p.b>56;
        if (x>382 && x<400 && y>452) return p.b>p.r+12;
        if (x>1508 && x<1516 && y>504 && y<531) return p.b>38;
        break;
    case 64: // Hanging crystal fringe.
        if (x>782 && x<894 && y<312) return p.b>p.r+15 && p.b>145;
        break;
    case 66: // Gallery rail, shearling chairs, lamp, table and books.
        if (x>1100) return p.b>p.r+19;
        if (x>505 && y>458) return p.b>p.r+5;
        break;
    case 70:
        if ((x<324 && y>180 && y<288) || (x>1174 && y>350))
            return p.b>p.r || (p.r<45 && p.g<56);
        break;
    case 73:
        if (x<230 && y<402) return p.r<1.7f*p.g && p.g>80 && p.g>p.b*.85f;
        break;
    case 67: { // Backlit leaves above the hydrangeas, then the jug handle and lemons.
        if (y<307 || x>1131) break;
        if (y<360) {
            if (x<996) return y<std::min(345+.012f*(x-935)*(x-935),330+.017f*(x-975)*(x-975));
            if (x>1099 || (x<1039 && y<315) || (x>1058 && y<319)) break;
            if (x<1002 && y<328) break;
            if (x<1013 && y>337) return p.r<106;
            if (x>1031 && x<1041 && y<336) break;
            return p.r+p.g<2*p.b+58 && p.r<156;
        }
        if (y<430) {
            if (x<1056 || (x<1070 && y>381)) return false;
            if (x<1083 && y<427) return p.r<130;
            if (x<1076) return p.r+p.g<2*p.b+62;
        } else {
            if (x<948) return y<454 ? p.g>111 : x<929.6f+.006f*(y-470)*(y-470);
            if (x<1016) return false;
            if (x<1025 && y>446 && p.r>81) return false;
            if (x<1076 && y<457 && p.r+p.g>2*p.b+80) return false;
            if (y>=456 && y<479)
                return y<467+.048f*(x-1043)*(x-1043) && y<456+.061f*(x-1066)*(x-1066)
                       && y<465+.052f*(x-1096)*(x-1096);
            if (y>=479 && x<1131-.018f*(y-479)*(y-479)) return false;
        }
        break;
    }
    case 75: // Flowering branches against the sky and the rooftops.
        if (x>608 && y>263 && y<456) {
            if (y<385) return p.b>178 && p.r>140;
            if (y<415 && x>616 && y<399+.15f*(x-616)) return p.b>p.r-3 && p.b>67;
            if (x>676 && y<426) return p.b>p.r-11;
            if (x>704 && y>429) return p.r<p.b+16;
        }
        break;
    default: break;
    }
    return true;
}

// Use each collection’s plate dimensions for hand-traced glass. Include
// the edge of each pane so replacements hide the original landscape.
inline bool glass(int scene, float x, float y) {
    x *= scene >= firstWideRoom ? 1672 : 1600;
    y *= scene >= firstWideRoom ? 941 : 900;
    auto between = [](float p, float a, float b) { return p>a && p<b; };
    auto X = [&](float a,float b) { return between(x,a,b); };
    auto Y = [&](float a,float b) { return between(y,a,b); };
    auto sq = [](float v){ return v*v; };
    switch (scene) {
    case 4: { // Christmas Eve, four faces of the bay
        float z=x-.005f*y;
        if (between(z,738,785.5f) || between(z,791,847.5f)) {
            float u=x-738;
            return Y(82+.07f*u,198.5f+.041f*u) || Y(204+.035f*u,318.5f+.01f*u) ||
                   Y(323.5f+.01f*u,441-.03f*u);
        }
        if (X(919,1039.5f)) {
            float u=x-919;
            return Y(89-.06f*u,202.5f-.046f*u) || Y(208-.044f*u,320-.018f*u) ||
                   Y(324.5f-.018f*u,438);
        }
        if (between(z,1081,1145.5f) || between(z,1150,1214.5f) ||
            between(z,1219.5f,1285.5f) || X(1291+.005f*y,1361.5f)) {
            float u=x-1080;
            // The chair rises in front of the two right panes.
            float d=std::max(0.f,1296-x);
            if (y>390-.12f*(x-1309)+d*d*d/160) return false;
            return Y(79-.064f*u,196-.042f*u) || Y(201-.042f*u,317.5f-.018f*u) ||
                   Y(322-.017f*u,439);
        }
        if (X(1427,1480+.005f*y) || X(1486+.005f*y,1533+.004f*y)) {
            float u=x-1427;
            return Y(55-.22f*u,181-.126f*u) || Y(186-.126f*u,312-.044f*u) ||
                   Y(317-.044f*u,381+.05f*u);
        }
        return false;
    }
    case 15: // chalet, rounded chair arm in front of the sheepskin
        if (x<956 || !Y(155,583)) return false;
        if (x<1179 || y<552) return true;
        if (x<1211) return sq((x-1211)/32)+sq((y-581)/28)>1;
        return y<552+.012f*(x-1211);
    case 16: // Christmas hearth, lower sash offset to the right
        if (y<26 || Y(33,156))
            return X(1307,1391) || X(1397,1481) || X(1487,1571);
        return (Y(173,306) || Y(312,448)) &&
               (X(1313,1397) || X(1405,1489) || X(1496,1579));
    case 17: { // library curtains and receding sash
        float left=y<196 ? 39-.05f*y : y<375 ? 29-.13f*(y-196) :
                   y<460 ? 6 : 5+.14f*(y-460);
        bool upper=y<129+.206f*x;
        if (upper) return (X(left,100) || X(117,206) || X(210,290) || X(302,381))
            && !Y(.31f*x-76,.31f*x-70);
        return (X(left,102-.009f*y) || X(117,205) || X(211,290-.007f*y) ||
                X(302,382-.006f*y)) && y<643-.134f*x &&
               y>150+.196f*x && !Y(381+.045f*x,388+.043f*x);
    }
    case 18: return X(913-.007f*(y-188),1520-.006f*(y-188)) &&
                    Y(188-.007f*(x-911),532+.004f*(x-911));
    case 19: { // Nordic corner glazing behind the lounge chair
        if (x<52) return x<y+23 && y<663+.33f*(52-x);
        if (!X(113,830) || !(y<17 || Y(42,645+.004f*(x-113)))) return false;
        if (y<441 || x>709 || x<247+.27f*(y-458)) return true;
        if (y<458 && x<258+.07f*sq(y-456)) return true;
        if (x<445+.47f*(y-444)) return false;
        // The arm rail and its two supports sit in front of the snow.
        float v=y+.09f*(x-495);
        if (v<535 || x>689) return true;
        if (v<546) return x>688-.14f*sq(v-537);
        return x>506+.17f*(y-550) && !X(653+.185f*(y-539),667+.185f*(y-539));
    }
    case 20: { // inn, diamond lead cames vary in pitch between sashes
        if (x>1309) return Y(83-.044f*(x-1309),493+.015f*(x-1309));
        if (!(X(108,170) || X(183,245)) || !(Y(120,211) || Y(222,355))) return false;
        bool upper=y<220, right=x>180;
        float u=x-(upper ? 109.5f : 110.5f)-(right ? 76 : 0), v=y-(upper ? 121.5f : 224.5f);
        float a=u+(upper ? .677f : .7f)*v+(right ? 7.2f : 4.8f);
        float b=u-(upper ? .693f : right ? .73f : .715f)*v+(right ? 1.9f : -.15f);
        return std::abs(std::remainder(a,(upper ? 31.75f : 31.3f)+(right ? .3f : 0)))>.9f &&
               std::abs(std::remainder(b,upper || right ? 32.05f : 31.75f))>.9f;
    }
    case 21: // coast, blanket in front of the lower right panes
        if (Y(34,240)) return X(922,1053) || X(1060,1190) || X(1226,1355) || X(1362,1490);
        if (x>1332 && y>455+.007f*sq(x<1406 ? x-1406 : .58f*(x-1406))) return false;
        return Y(253,488) && (X(922,1054) || X(1061,1192) || X(1229,1358) || X(1365,1493));
    case 22: { // manor, French windows behind the curtains and chair
        if (x<380 && y>std::min(541+.55f*(x-210),574+.12f*(x-268))) return false;
        if ((X(347,372) || X(417,435)) && Y(398,413)) return false;
        if (!(X(191,272) || X(284,371) || X(417,508) || X(520,610)) ||
            x<220-.146f*y) return false;
        float u=x-220;
        return y<21-.022f*u || Y(31-.021f*u,149-.021f*u) ||
               Y(158-.016f*u,275-.008f*u) || Y(285-.008f*u,402) ||
               Y(411,530+.009f*u) || Y(539+.008f*u,662+.014f*u);
    }
    case 23: return x>1018 && Y(63,560);
    case 24: { // loft, rolled leather corner in front of the steel sashes
        if (x>1319 && y>515 && (x>=1358 || y>=532 ||
            sq((x-1358)/39)+sq((y-532)/17)<1)) return false;
        float u=x-.005f*y;
        if (x>1400)
            return (between(u,1417,1499) || between(u,1504,1586) || u>1591) &&
                   (y<55.5f || Y(75,250) || Y(256,442.5f) || y>447);
        float v=y-.003f*(x-917);
        return (between(u,917.5f,999) || between(u,1004,1088) ||
                between(u,1109,1190) || between(u,1195,1277) || between(u,1282,1365))
               && (v<53.5f || (v>73.5f && y<254.5f) ||
                   Y(260,443.5f-.002f*(x-917)) || Y(448-.002f*(x-917),585));
    }
    case 25: { // great hall, stone mullions below the tracery
        if (!X(1274,1526) || !Y(21,566)) return false;
        if (y<228) return true;
        float u=x-.011f*(y-225);
        return between(u,1283.5f,1331.5f) || between(u,1340,1391) ||
               between(u,1399.5f,1453) || between(u,1462,1518+.005f*(y-225));
    }
    case 26: { // The violet rim light on iron and brass stays indoors.
        if (!X(87,422) || !Y(28,622-.05f*(x-175))) return false;
        if (y<230) return true;
        float u=x+.006f*(y-230);
        if (between(u,161,166) || X(175-.005f*(y-230),184-.003f*(y-230)) ||
            between(u,314,324)) return false;
        if (Y(363+.117f*(x-100),369+.117f*(x-100))) return false;
        // Reflected sky on the telescope barrel runs right across its face.
        if (x>328 && Y(std::max(351.f,351+.53f*(x-350)),390+.53f*(x-350))) return false;
        if (y>340 && x<91+.18f*(y-340)) return false;
        return y<532 || x>126+1.1f*(y-532) || x>164+.15f*(y-568);
    }
    case 27: return sq((x-347-.035f*(y-409))/218)+sq((y-409)/232)<1 && (x>348 || y<543);
    case 28: { // two pointed arches
        float dx=std::abs(x-(x<1100 ? 952 : 1264));
        float rise=(x<1100 ? 177 : 170)-y;
        return dx<(x<1100 ? 111 : 115) && y<(x<1100 ? 602 : 606) &&
               (rise<0 || sq(dx+39)+sq(rise)<sq(154.f));
    }
    case 29: { // skyline behind the sofa, flowers and column
        float u=x-134;
        if (!(X(132+.018f*y,1022) || X(1048,1084-.007f*y) ||
              X(1176-.01f*y,1197-.006f*y)) ||
            !Y(78+.123f*u-.000034f*u*u,592-.029f*u)) return false;
        if (x<410 && y>532+.00016f*sq(x-327) && x<403+.23f*(y-532)) return false;
        if ((X(151,183) && y>527+.42f*std::abs(x-167)) ||
            (X(177,215) && y>521+.67f*std::abs(x-192)) ||
            (X(274,355) && y>529+.13f*(x-274)) ||
            (X(306,355) && y>520+(x<341 ? .51f : .83f)*std::abs(x-341))) return false;
        if ((sq((x-618)/25)+sq((y-574)/25)<1) ||
            (sq((x-653)/25)+sq((y-579)/27)<1) ||
            (sq((x-673)/25)+sq((y-563)/27)<1) ||
            (sq((x-701)/26)+sq((y-563)/27)<1) ||
            (x>719 && y>549 && x<721+.68f*(y-549))) return false;
        return true;
    }
    case 30: { // brownstone corner window behind the chaise
        float v=y+.045f*(x-973);
        if (v<218) {
            if (v>213 && (X(1088,1104) || X(1425,1445))) return false;
            return X(972,1231) || X(1303,1576);
        }
        if (v<233) return false;
        return (X(971,1229) && y<513 && (y<461+.039f*(x-983) || x>1153+.44f*(y-467))) ||
               (X(1301,1576) && y<516+.03f*(x-1301));
    }
    case 31: { // executive office with a green banker's lamp
        float u=x+.009f*y;
        if (y<16+.112f*(x-178))
            return X(179,306) || X(321,459) || X(473,593) || X(605,678);
        if (!between(u,179,676.5f) || !Y(41+.103f*(x-177),458-.014f*(x-176))) return false;
        if ((y>411 && between(x,270.5f,287.5f)) ||
            (Y(339,387) && X(236,290) && sq((x-284)/47)+sq((386-y)/52)<1)) return false;
        return true;
    }
    case 32:
        if (X(1458,1484) && Y(303,312)) return false;
        return x>523 && Y(171-.027f*(x-521),418+.002f*(x-521));
    case 33: // oval portholes viewed obliquely, inside the polished bevel
        return sq((x-225.3f-.057f*(y-336))/93.5f)+sq((y-336)/119)<1 ||
               sq((x-537.3f-.043f*(y-346))/70.5f)+sq((y-346)/98)<1;
    case 34: return (X(298-.01f*(y-277),438) && Y(279,559)) ||
                    (X(1185,1328+.018f*(y-276)) && Y(277,559));
    case 35: { // conservatory garden elevation
        float u=x-1027;
        if (Y(216-.10f*u,223-.10f*u)) return false;
        if (X(1035,1511+.021f*y)) return Y(154-.128f*u,568+.033f*u);
        if (x>1553) return Y(91,581);
        if (X(907,910) || X(944,948)) return false;
        return X(861,999) && Y(171,548) && !Y(298,302) && !Y(376,380) && !Y(456,460);
    }
    case 36: { // bedchamber
        float dx=std::abs(x-625);
        return dx<118 && y<468 && (y>=208 || sq(dx+21)+sq(208-y)<sq(140.f));
    }
    case 37: // croft, sloping sea window
        return x>1285-.017f*(y-80) && Y(78-.18f*(x-1278),522+.126f*(x-1278));
    case 38: { // open linen-room casement, outer reveal on the right
        if (X(113,351)) return Y(81+.213f*(x-113),474-.045f*(x-113));
        float u=x+.006f*y;
        return (between(u,69,78) || between(u,86,95)) && Y(74,461+.24f*(x-71)) &&
               !Y(181-.66f*(x-71),196-.66f*(x-71)) && !Y(321-.24f*(x-71),334-.24f*(x-71));
    }
    case 39: return x>832-.019f*(y-160) &&
                    Y(162-.14f*(x-829),507+.04f*(x-829));
    case 40: { // mariner's cottage
        float u=x-75;
        return (X(75,260) || X(302,465+.005f*y)) &&
               (Y(63+.087f*u,263+.040f*u) || Y(277+.034f*u,485-.017f*u));
    }
    case 41: { // piano at the bottom of the left sash
        float u=x-309;
        float v=x-.005f*y;
        return (between(v,309,401.5f) || between(v,430,512)) &&
               (y<4+.104f*u || Y(12+.104f*u,161+.055f*u) ||
                Y(167+.054f*u,312+.007f*u) || Y(317+.009f*u,467-.032f*u));
    }
    case 42: { // newsroom, desk lamp and typewriter
        float u=x-1036;
        if (y<87-.068f*u) return X(1037,1482) && !(X(1223,1251) && y>67);
        if (!X(1034-.012f*(y-104),1481-.021f*(y-77)) ||
            !Y(103-.061f*u,393+.041f*u)) return false;
        if (x>1422 && Y(150,244) && sq((x-1527)/105)+sq((y-244)/94)<1) return false;
        return (x<1358 || y<403) && (x<1378 || y<391) && (x<1423 || y<378);
    }
    case 43: { // chapel, skewed arch seen from the side
        if (!X(263-.012f*(y-139),463-.006f*(y-231)) || y>653-.108f*(x-257))
            return false;
        if (x<322) return y>170 || sq(x-322)+sq(y-170)<sq(63.f);
        return y>249 || sq(x-322)+sq(y-249)<sq(143.f);
    }
    case 44: return X(1348-.004f*(y-185),1498) &&
                    Y(185-.124f*(x-1347),539+.039f*(x-1347));
    case 45: return sq((x-566.5f-.009f*(y-357))/183)+sq((y-357)/192)<1;
    case 46: { // Moroccan garden arch
        // The two sides of the arch are foreshortened by different amounts.
        float left=sq(std::max(0.f,207-y)/187), right=sq(std::max(0.f,196-y)/170);
        return y<482 && X(1222+126*left,1486-right*(64+54*right));
    }
    case 47: { // desert, sunlit rim of the leather chair
        if (x>773 || !Y(13+.118f*x,505-.037f*x)) return false;
        if (x<36) return x<6+.25f*std::max(0.f,y-484) || y<454+.016f*sq(36-x);
        if (x<125) return y<429+.28f*(125-x);
        if (x<177) return y<427+.0038f*sq(x-151);
        if (x<248) return y<429+.18f*(x-177);
        return y<(x<260 ? 442+.65f*(x-248) : 450+2.2f*(x-260));
    }
    case 48: return (X(1219,1347) || X(1366,1515)) &&
                    (Y(184-.066f*(x-1215),318-.026f*(x-1215)) ||
                     Y(333-.017f*(x-1215),467+.016f*(x-1215)));
    case 55: { // The glasshouse's central picture window, below the fanlight.
        return X(791+.003f*(y-348),1223+.003f*(y-348)) &&
               Y(349-.002f*(x-791),653);
    }
    case 56: { // Oxford gallery. Six casements, raked lintel, curtain and sofa.
        if (x<302 || x>682 || y>=560 || y<138) return false;
        float u=x-340;
        if (y<138+.122f*u || Y(220+.102f*u,233+.097f*u) ||
            Y(348+.066f*u,361+.063f*u) || y>560-.003f*u) return false;
        float left=344-.068f*(y-138)-.00018f*sq(y-218);
        float right=641+.00044f*sq(std::max(0.f,y-215));
        if (x<left || x>right || (x<307 && y>498) || (x>677 && y>539)) return false;
        if (X(359.5f-.003f*(y-150),372) || X(431-.004f*(y-150),446.5f) ||
            X(500.5f,513) || X(567-.002f*(y-150),580.5f) || X(632.5f,643)) return false;
        if (X(329,331) || X(400.5f,402.5f) || X(472,474.5f) ||
            X(538,540) || X(605.5f,607)) return false;
        return !(Y(178+.116f*u,181+.116f*u) || Y(273+.085f*u,276+.085f*u) ||
                 Y(311+.074f*u,313+.074f*u) || Y(404+.052f*u,406+.052f*u) ||
                 Y(446+.034f*u,448+.034f*u) || Y(488+.025f*u,490+.025f*u) ||
                 Y(530+.012f*u,532+.012f*u));
    }
    case 57: { // Fjord great room. Two sidelights and a braced panoramic window.
        if (X(566.5f,607.5f)) return Y(458+.084f*(x-566),617);
        if (X(1592,1600)) return Y(386,582);
        return X(680,1461.5f) && Y(455-.09f*(x-680),617+.034f*(x-680)) &&
               y>x-1052 && (y<609 || x<1414);
    }
    case 58: { // Lake Como salon. Tripartite French doors and stone balustrade.
        if (!X(378,771) || !Y(195,605) || Y(298,311.5f) || Y(564,571)) return false;
        if (X(429,431.5f) || X(528,530.5f) || X(619.5f,621.5f) || X(719.5f,722)) return false;
        if (y>353 && y<524 && std::abs(std::remainder(y-361.5f,51.5f))<1.2f) return false;
        if (x<474.5f)
            return (x>=390 || y<311) && (y>285 || sq((x-432)/54)+sq((y-285)/60)<1);
        if (X(489,570) || X(579.5f,661.5f))
            return y>258 || sq((x-575)/87)+sq((y-258)/62)<1;
        return x>676 && (y>286 || sq((x-718)/54)+sq((y-286)/61)<1);
    }
    case 59: { // Manhattan sky lounge, sloping transoms and the mezzanine return.
        if (X(757.5f,806)) return Y(221+.53f*(x-758),358-.12f*(x-758)) ||
                                 (x>759 && Y(422+.21f*(x-760),589));
        float u=x-283;
        if (!X(283-.0015f*y,660-.016f*y) || y<.641f*(x-409) || y>608) return false;
        if (X(304.5f,317) || X(433-.002f*y,441.5f) || X(534-.0015f*y,540.5f) ||
            X(613-.002f*y,619)) return false;
        if (Y(40+.519f*u,50+.515f*u) || Y(234+.318f*u,241+.31f*u) ||
            Y(450+.092f*u,455+.087f*u) || Y(587-.036f*u,591-.034f*u)) return false;
        if (x<426) return y<580-.06f*(x-305) || (x>309 && y<588-.031f*(x-309));
        if (x<503 && y>586) return false;
        return y<(x<606 ? 602 : 584);
    }
    case 60: { // Kyoto maple hall, between the two dark sliding tracks.
        return X(660,1394) && Y(394-.005f*(x-660),620);
    }
    case 61: { // Sonoran hacienda. Full desert view with small return casements.
        if (X(383,895.5f)) return Y(344,569.5f);
        if (X(238,241.5f)) return Y(403,539) && !Y(439,444) && !Y(488,493);
        if (X(106,119) || X(131,143))
            return Y(363,524) && !Y(385+.15f*(x-106),391+.15f*(x-106)) &&
                   !Y(462+.1f*(x-106),468+.1f*(x-106));
        if (X(1500,1515) || X(1529,1547))
            return Y(347,543) && !Y(390-.144f*(x-1515),396-.144f*(x-1515)) &&
                   !Y(466-.06f*(x-1515),472-.06f*(x-1515));
        return false;
    }
    case 62: { // Pointed lancet, above the stone sill.
        if (!X(963,1079) || !Y(272,586)) return false;
        return y>366 || sq(std::abs(x-1021)+46)+sq(y-366)<sq(104.f);
    }
    case 63: { // Cape Cod boathouse, with two high bands of clerestory windows.
        if (X(696,1315)) return Y(299-.002f*(x-696),558.5f);
        if (X(15,40) || X(43,68) || X(91.5f,110) || X(113,133)) {
            float d=x-15;
            return Y(7+.61f*d,135+.46f*d) && !Y(52+.56f*d,55+.56f*d) &&
                   !Y(94+.51f*d,97+.51f*d);
        }
        if (X(1571,1580) || X(1596,1612) || X(1615,1627) || X(1647,1668) || x>1671) {
            float d=1672-x;
            return Y(49+.62f*d,165+.435f*d) && !Y(96+.55f*d,99+.55f*d) &&
                   !Y(133+.49f*d,136+.49f*d);
        }
        return false;
    }
    case 64: { // Paris music room. Tied-back velvet curtains and two mullions.
        if (!Y(291.5f,564) || X(574,581.5f) || X(1058,1065.5f)) return false;
        float v=y-292;
        if (!X(std::max(504.f,551-.11f*v-.00064f*v*v),
               std::min(1120.f,1072+.10f*v+.00068f*v*v))) return false;
        return !(X(837,842) && y<318) && sq((x-839.5f)/7)+sq((y-326)/10)>1;
    }
    case 65: return X(826.5f,1280) && Y(332,578.5f); // Atlas garden riad
    case 66: { // Moonlit mountain barn. Main picture window and upper gallery.
        if (x>1100) return X(1164,1220) && Y(137-.10f*(x-1164),204-.08f*(x-1164));
        return X(378,750.5f) && Y(179+.133f*(x-378),541-.014f*(x-378));
    }
    case 69: { // Alpine kitchen. Leave out the island, tap and pendant.
        if (!X(1024.5f,1648.5f) || !Y(148.5f-.074f*(x-1024),568+.062f*(x-1365))) return false;
        if (y<187 && X(1105,1111)) return false;
        if (x<1148 && x<1141+.326f*(y-196) &&
            Y(162+.296f*(x-1024),std::min(218.f,196+.224f*(x-1024)))) return false;
        if (x<1365.5f && y>=449+.031f*(x-1050)) return false;
        if (x<1104 && y>340 && y<461) {
            if (y<389) return !Y(0,390) || sq(x-1035)+sq(y-389)<sq(31) ||
                              sq(x-1035)+sq(y-389)>sq(41.5f);
            if (X(y>435?1057:1066,y>438?1078:1075.5f) || (x>1089 && x<1094 && y>429)) return false;
        }
        return true;
    }
    case 70: { // Copper bath, stepped right edge around the filler.
        if (!X(270,1205.5f) || !Y(32+.120f*(x-270),591-.053f*(x-270))) return false;
        if (x>1156 && y>337) {
            if (x>1184 && Y(338.5f,350)) return false;
            if (x<1185 && y<375) {
                float r=sq(x-1186)+sq(std::min(y,365.f)-365);
                if (r<sq(27) && r>sq(16)) return false;
            }
        }
        if (y<455) return true;
        if (x>1000) return y<455.5f+.00094f*sq(x-1142);
        if (x>460) return y<510.4f-.000295f*sq(x-688);
        if (y<502) return y<487.8f+.0028f*sq(x-409) || x<365;
        return x<365 || (y>515 && x<394+.25f*(y-515));
    }
    case 71: // Pacific headlands.
        return X(27,960) && Y(180+.0287f*(x-27),516.5f-.027f*(x-27));
    case 72: { // Travertine bath. The vanity and the bronze floor tap cross the glass.
        if (!X(232,1386) || !Y(112,632) || (x>1309 && y>463.5f)) return false;
        if (x<257 && y>576) return false;
        if (y>493 && x<466) {
            if (y>558 && X(289,340.5f)) return false;
            if (X(322,337) && y>=542) return false;
            if (y<546 && X(321,465)) {
                float d=sq(x-std::clamp(x,370.f,417.f))+sq(y-543);
                if (d<sq(48.5f) && d>sq(31.5f)) return false;
            }
        }
        if (y<568 || x<360 || x>1239) return true;
        if (x<520) return y<569+.00056f*sq(x-489)+.0038f*sq(std::max(0.f,434-x));
        if (x<780) return y<569.5f+.061f*(x-520);
        if (x<1100) return y<585+.032f*(x-780);
        return y<595+.0011f*sq(x-1084);
    }
    case 73: { // Kyoto kitchen: garden, cedar mullion and iron teapot.
        if (X(152.5f,226) && Y(163.5f,505)) {
            float d=sq(x-231)+sq((y-484)*1.41f);
            return d>sq(60) || d<sq(50);
        }
        return X(312.5f,1048) && Y(150.5f,545.5f) && (y<504 || x>679);
    }
    case 74: // The hinoki bath’s filling spout.
        return X(430.5f,1246-.006f*(y-88)) && Y(87,431) && (x<1208 || y<424-.55f*(x-1208));
    case 67: { // Lake Como kitchen. Foreshortened arch, linen blind and marble island.
        if (!X(925.7f,1593) || !Y(88.5f-.093f*(x-1085),569+.032f*(x-1226))) return false;
        if (x<1226 && y>(x<1024 ? 496 : 497.6f+.035f*(x-1125))) return false;
        if (x>=1226 && y>500 && sq((x-1225)/11)+sq((y-513)/13)<1) return false;
        if (x<1276) return y>=309 || sq((x-1275)/349.5f)+sq((y-309)/263)<1;
        return y>=287 || sq((x-1282)/312.8f)+sq((y-287)/240)<1;
    }
    case 68: { // Marble bath. The two sides of the arch have different spring lines.
        if (!X(475.8f,1273.7f) || y>469.4f) return false;
        if (x<875) return y>=310 || sq((x-836)/360.5f)+sq((y-310)/334)<1;
        return y>=299 || sq((x-925.5f)/348.5f)+sq((y-299)/324.5f)<1;
    }
    case 75: { // Paris kitchen. Chair back, transoms and the island.
        if (X(148.6f+.002f*y,402.35f)) {
            float u=x-150;
            if (!Y(46.8f+.13f*u,641.7f-.076f*u) || Y(113.25f+.104f*u,120.75f+.103f*u)) return false;
            if (y>565 && x<240) {
                if (y>587) return x>239-.228f*(y-587);
                return sq((x-202)/(x<202 ? 53 : 37))+sq((y-587)/21)>=1;
            }
            return true;
        }
        float u=x-523;
        return X(522.65f+.002f*y,712.2f) && Y(95.2f+.127f*u,545.2f-.072f*u)
               && !Y(152+.104f*u,159+.102f*u);
    }
    case 76: { // Paris bath. Left casement behind the hand shower, then the tub rim and curtain.
        if (X(771.5f+.004f*sq(std::max(0.f,39-y)),872.25f)) {
            if (Y(55-.18f*(x-772),68.6f-.176f*(x-772)) || y>515+.015f*(x-772)) return false;
            if (x>865 && Y(322,347) && sq((x-872)/6)+sq((y-334)/12)<1) return false;
            if (x<804 && y>395) {
                float d=std::max(0.f,433-y);
                float hose=790.2f+.11f*(y-433)-sq(d)*(.006f+.00021f*d);
                if (std::abs(x-hose)<2.9f || (Y(460,470) && x<779)) return false;
                if (std::abs(x-775.7f+.0033f*sq(y-477))<2.2f) return false;
            }
            return true;
        }
        if (X(909,1374)) {
            if (Y(28.5f-.157f*(x-910),43-.15f*(x-910)) || y>564.4f+.09f*(x-1216)) return false;
            if (x<1097) return y<517.2f+.014f*(x-910)+.00014f*sq(std::max(0.f,x-1010));
            if (x<1216.5f) return y<554 && sq((x-1097)/119.5f)+sq((y-554)/32)>1;
            return true;
        }
        if (x<1414.4f || y>581.5f+.099f*(x-1415)) return false;
        float curtain=1455.65f+y*(.192f+y*(-.000085f+.000000884f*y));
        return x<(y<420 ? curtain : 1589.f-.227f*(y-420));
    }
    default: return false;
    }
}

} // namespace scenery
