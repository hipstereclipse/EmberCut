#pragma once
#include "frame.hpp"
#include <cmath>

namespace scenery {

// Reject interior silhouettes finer than the geometric outlines. Only sample
// the original still here, never the luminosity of the replacement view.
inline bool glassDetail(int scene, float x, float y, Pixel p) {
    x *= 1600;
    y *= 900;
    switch (scene) {
    case 4:
        if (x>958 && x<1024 && y>382) return p.b>p.r+7;
        break;
    case 15:
        if (x>1160 && y>424) return p.b>p.r;
        break;
    case 19:
        if (x>250 && x<710 && y>540 && (x<680 || y>586)) return p.r<=p.b+9;
        break;
    case 25: // trefoils carved in the head of the Gothic arch
        if (y<228) return p.b>118;
        break;
    case 26: // telescope, curtain and tracery against violet sky
        if (y>454 && y<533 && ((x>124 && x<157) || (x>165 && x<172) ||
            (x>184 && x<312) || (x>325 && x<398))) return true;
        return (p.b>p.g+8 && p.b>46) || (p.b>180 && p.r<p.b+12);
    case 27:
        if (x<368 && y>504) return p.g>=p.r || p.b>p.r;
        break;
    case 31: // the stem, pull and shade of the banker's lamp
        if (x>226 && x<418 && y>318 && y<392) return p.b>p.r+5 && p.b>72;
        if (x>264 && x<303 && y>382) return p.b>p.r && p.b>48;
        break;
    case 32:
        if (x>1420 && y>269 && (y<348 || x>1564)) return p.b>p.r && p.b>74;
        if (x>542 && x<697 && y>382) return p.b>p.r*.84f;
        break;
    case 33: // brass portholes against the blue sea
        return p.b>p.r+3 && p.b>23;
    case 35: // conserve the iron filigree and indoor palms
        if (x<1008 || x>1540) return p.b>68 && p.g>84;
        if (y<240-.109f*(x-1020)) return p.b>59 && p.g>82;
        if (x>1496 && y>447 && y<502) return p.b>60;
        break;
    default: break;
    }
    return true;
}

// Trace the visible glass at a common 1600 × 900 reference size. Coordinates
// include the edge of each pane so a replacement hides the old exterior.
inline bool glass(int scene, float x, float y) {
    x *= 1600;
    y *= 900;
    auto between = [](float p, float a, float b) { return p>a && p<b; };
    auto X = [&](float a,float b) { return between(x,a,b); };
    auto Y = [&](float a,float b) { return between(y,a,b); };
    auto sq = [](float v){ return v*v; };
    switch (scene) {
    case 4: { // Christmas Eve, four faces of the bay
        if (X(737,786) || X(790,851))
            return Y(81+.07f*(x-738),202) || Y(204,320) || Y(323,441);
        if (X(917,1040))
            return Y(89-.06f*(x-917),201) || Y(204,320) || Y(322,439);
        if (X(1080,1147) || X(1150,1216) || X(1218,1287) || X(1290,1362)) {
            float u=x-1080;
            if (x>1275 && y>381 && (x>1315 || y>390+.46f*(1295-x))) return false;
            return Y(79-.064f*u,196-.037f*u) || Y(199-.036f*u,317-.017f*u) ||
                   Y(320-.013f*u,440);
        }
        if (X(1422,1482) || X(1485,1535)) {
            float u=x-1422;
            return Y(55-.22f*u,182-.10f*u) || Y(184-.10f*u,311-.038f*u) ||
                   Y(313-.04f*u,383);
        }
        return false;
    }
    case 15: // chalet, carved around the chair and sheepskin
        if (x<955 || !Y(154,583)) return false;
        return x<1197 || (y<566 && x<1341) || y<454 || (x<1367 && y<545) ||
               (x<1436 && y<488-.49f*(x-1384));
    case 16: // Christmas hearth, lower sash offset to the right
        if (y<26 || Y(33,156))
            return X(1307,1391) || X(1396,1481) || X(1486,1571);
        return (Y(173,306) || Y(310,448)) &&
               (X(1312,1397) || X(1404,1489) || X(1496,1579));
    case 17: { // library curtains and receding sash
        float left=y<138 ? 37-.036f*y : y<361 ? 32-.12f*(y-138) :
                   y<438 ? 3 : .14f*(y-442);
        return (X(left,99) || X(116,206) || X(210,289) || X(301,383)) &&
               y<644-.134f*x && !Y(134+.194f*x,151+.195f*x) &&
               !Y(381+.044f*x,387+.04f*x) && !Y(.31f*x-76,.31f*x-72);
    }
    case 18: return X(911,1520) && Y(188-.007f*(x-911),533);
    case 19: // Nordic corner glazing behind the lounge chair
        if (x<52) return (y<30 && x<y+23) || Y(30,663+.33f*(52-x));
        if (!X(110,830) || !(y<17 || Y(40,645))) return false;
        if (y<441 || x>709 || x<247+.27f*(y-458)) return true;
        if (y<458 && x<274-.96f*(y-441)) return true;
        if (y<=540) return x>444+.47f*(y-442) &&
            (y<538-.089f*(x-495) || x>689 || (x>667 && y>532));
        return x<270+.27f*(y-458) || x>475;
    case 20: { // inn, with a leaded diamond pattern on the left
        if (x>1309) return Y(83-.044f*(x-1309),493+.015f*(x-1309));
        if (!(X(107,171) || X(182,247)) || !(Y(118,212) || Y(220,357))) return false;
        float u=x-(x<180 ? 109.f : 184.6f), v=(y-(y<220 ? 120 : 222))*.70f;
        return std::abs(std::remainder(u+v,30.8f))>1.2f &&
               std::abs(std::remainder(u-v,30.8f))>1.2f;
    }
    case 21: // coast, blanket in front of the lower right panes
        if (Y(33,240)) return X(922,1053) || X(1059,1191) || X(1226,1355) || X(1361,1493);
        return Y(252,489) && (X(922,1054) || X(1060,1193) || X(1228,1358) || X(1365,1495)) &&
               (x<1328 || y<455 || (x<1380 && y<487-.59f*(x-1328)));
    case 22: { // manor, French windows behind the curtains and chair
        if (x<380 && y>562+.19f*(x-236)) return false;
        if (X(346,435) && Y(398,411)) return false;
        if (!(X(187,272) || X(283,371) || X(417,509) || X(519,611)) ||
            x<220-.146f*y) return false;
        float v=y+.016f*(x-220);
        return v<20 || between(v,29,147) || Y(152,274) ||
               Y(281,402) || Y(411,532) || Y(537,665);
    }
    case 23: return x>1017 && Y(62,562);
    case 24: { // loft, steel frame and sofa back
        if (x>1320 && y>516) return false;
        float u=x-.006f*y;
        return (between(u,917,1000) || between(u,1004,1092) || between(u,1108,1190) ||
                between(u,1194,1278) || between(u,1281,1367) || X(1417,1499) ||
                X(1503,1586) || x>1590) &&
               (y<55 || Y(73,256) || Y(258,444) || Y(447,585));
    }
    case 25: { // great hall, stone mullions below the tracery
        if (!X(1274,1526) || !Y(21,566)) return false;
        if (y<228) return true;
        float u=x-.014f*(y-225);
        return between(u,1281,1331) || between(u,1339,1392) ||
               between(u,1399,1454) || between(u,1462,1519);
    }
    case 26: return X(87,428) && Y(28,632-.04f*(x-175));
    case 27: return sq((x-347-.044f*(y-409))/218)+sq((y-409)/232)<1 && (x>338 || y<543);
    case 28: { // two pointed arches
        float dx=std::abs(x-(x<1100 ? 952 : 1264));
        float rise=(x<1100 ? 177 : 170)-y;
        return dx<(x<1100 ? 111 : 115) && y<(x<1100 ? 602 : 606) &&
               (rise<0 || sq(dx+39)+sq(rise)<sq(154.f));
    }
    case 29: { // skyline behind the sofa, flowers and column
        float u=x-134;
        if (!(X(133+.012f*y,1022) || X(1047,1084) || X(1172,1197)) ||
            !Y(77+.09f*u,588-.026f*u)) return false;
        if (x<409 && y>535-.014f*u) return false;
        if ((X(177,215) && y>521+.68f*std::abs(x-192)) ||
            (X(271,354) && y>520+.43f*std::abs(x-338))) return false;
        if ((sq((x-615)/25)+sq((y-571)/23)<1) ||
            (sq((x-671)/32)+sq((y-565)/29)<1) ||
            (sq((x-702)/29)+sq((y-565)/29)<1)) return false;
        return true;
    }
    case 30: { // brownstone corner window behind the chaise
        float v=y+.044f*(x-973);
        if (v<218) return X(972,1231) || X(1303,1576);
        if (v<232) return false;
        return (X(971,1229) && y<514 && (y<461+.05f*(x-983) || x>1151+.41f*(y-467))) ||
               (X(1301,1576) && y<516+.03f*(x-1301));
    }
    case 31: { // executive office with a green banker's lamp
        float u=x+.015f*y;
        if (y<16+.112f*(x-178))
            return X(178,306) || X(320,460) || X(472,593) || X(605,679);
        if (!between(u,178,679) || !Y(41+.103f*(x-177),458-.011f*(x-176))) return false;
        return true;
    }
    case 32: return x>521 && Y(171-.027f*(x-521),419);
    case 33: return sq((x-228)/103)+sq((y-337)/123)<1 ||
                    sq((x-539)/77)+sq((y-346)/103)<1;
    case 34: return (X(298-.01f*(y-277),438) && Y(277,561)) ||
                    (X(1185,1328+.018f*(y-276)) && Y(276,561));
    case 35: { // conservatory garden elevation
        if (X(1027,1511+.018f*y)) return Y(156-.128f*(x-1027),568+.03f*(x-1027));
        if (x>1552) return Y(91,581);
        return X(852,999) && Y(176,551);
    }
    case 36: { // bedchamber
        float dx=std::abs(x-625);
        return dx<119 && y<469 && (y>=208 || sq(dx+21)+sq(208-y)<sq(141.f));
    }
    default: return false;
    }
}

} // namespace scenery
