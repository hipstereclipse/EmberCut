"""Map a normalized viewer point back to a visible, editable window."""
from base64 import b64decode
from functools import lru_cache
from zlib import decompress

from util import LIB


_CLASSIC = {str(LIB/'props'/(room+ext)): room for room in ('room', 'cabin') for ext in ('.png', '.mp4')}


@lru_cache(maxsize=8)
def _mask(key):
    return decompress(b64decode(_MASKS[key]))


def source_point(project, clip, seconds, x, y):
    """Convert a viewer point to the unmirrored 16:9 background plate."""
    # Undo the camera crop, then the padding applied by engine.picture.
    from motion import camera_point
    x, y = camera_point(project, clip, seconds, x, y)
    ratio = project.get('width', 1920)/project.get('height', 1080) * 9/16
    x = .5 + (x-.5)*max(1, ratio)
    y = .5 + (y-.5)*max(1, 1/ratio)
    if clip.get('mirror'):
        x = 1-x
    return x, y


def top_picture(project, seconds):
    """Find the frontmost active picture with the same lane order as the renderer."""
    clips = project['clips']
    for track in ('V2', 'V1'):
        if project.get('mix', {}).get(track, {}).get('off'):
            continue
        for i in range(len(clips)-1, -1, -1):
            clip = clips[i]
            if (clip.get('track') == track and not clip.get('hidden')
                    and clip['start'] <= seconds < clip['start'] + clip['duration']):
                return i
    return -1


def pick_window(project, seconds, x, y):
    """Return the top picture clip index on glass, or -1 on walls, bars or other videos."""
    if not (0 <= x < 1 and 0 <= y < 1):
        return -1
    index = top_picture(project, seconds)
    if index < 0:
        return -1
    clip = project['clips'][index]
    key = clip.get('scene') or clip.get('room') or _CLASSIC.get(clip.get('path'))
    if not isinstance(key, str) or key not in _MASKS:
        return -1
    x, y = source_point(project, clip, seconds, x, y)
    if not (0 <= x < 1 and 0 <= y < 1):
        return -1
    bit = int(y*180)*320 + int(x*320)
    return index if _mask(key)[bit//8] & (128 >> (bit%8)) else -1


# Generated from the native glazing and classic room mattes. Each 320 × 180
# map has one bit per cell, so hover needs no scene compilation or image I/O.
# To refresh, run python3 test_window_pick.py --sample and replace this table.
_MASKS = {
    'room': b'eNrt1E9KBTEMBvApEboQ7BHqTerNpg8vliO8G9gj1F0XpTGjuJ1EEJ5/vg+y+0HSSZht+3l5dLoWXSxWYo9LTM3jMlN3sPDC9Opw91KDXG23L61pt5UV6i4eR+xwm6zYynLMN1PL9nxPuaeexp293KaOH6xn9NjL0dlwNGI/JizVOJZBbZ+RPa64XGB11XJpBtaN1N041V3qReRCMoytCT+rizIt10htlGVcy/e6Y77w7sz5WKuS4T77JqOvmh7VZjm/fDUjfbjTxamZWr0cc579M77umuXybR1b3yU73+vpW+Dg4ODg4OB+g+twcP/FIQiCIAiCIMifyBsNzGDw',
    'cabin': b'eNrt17ENgDAMAMF0tOw/DdmEMVxEJD0NLiwh0H19C3xr/22b94LjOI7jOI7jOO6Trs895ZJ/dBW7Ueyi1iW/MZLufMkdHMdxz06SJCnTAonP0Fc=',
    'chalet': b'eNrt17ENgDAMBVGjLMwGYbSM4hFcpkCBnia/sBQBd/Ur3FiyzYiIftF2PcLhcDgcDof7pCtRFbebFcG5eF810Yn3WojORddEd4jO1riR7FbNd4quiy5E57luKP/HEP+UnuwizVmdrhARERERvbEbf9iiPw==',
    'noel': b'eNrt1rENgCAURVEMBaUjOIqjfTdwJTfRESwplOcGQvE1xtxT34RQ8EII95JOybQEpy66d4c01rtWnbKVQZPXud73TXR0P+q+vgfuLPcl1velUzGt2uudXLtIR0f32ntrfefNdIyatbEvdHTsS/O+WB6UPvxvAgAAAAA86gLsLw7+',
    'study': b'eNrt1zFuwjAUxvGHMmT0EdIj9Aa5EjcIm8deqIKwkDFX8MZqNoaor0ZhrHj/FgmC+r75Jyf2s2w/0ZPqthk1y+1c3O44MDfVzGm03Gp2e+gOLXPDkblxWjOnG+iyO3ev74S6OjMn79AJcpVIQO5cBiROe6mRK6BBLpfFJq4cLWGw3UmnstrElQEr5HYiLXKTrAxXz/tlYxX36iJ0w5m5sZSPubxMF9zd5Rp3P6Z1d5frnuYSnAdzb/O9Gu3v9n059CP6v6aXkNA8onUzdLBf6BZfN3dLcn6uPfQ++nh1F/6rS+gdS12E7/Fotpe/6iusbuHqPgW4dOm3zFSavoQ5YU6YE4/H4/F4PJ6/5RuOU+uL',
    'adobe': b'eNrt1rEJACAMAEHFwdx/KWNtERAsBL2rf4AvBYAH9VhkWY07XdPpdDqdTqfT/dyN9GN3OwAA4MAE95oWJw==',
    'nordic': b'eNrt2E0KgzAUBOAXsnDpETyKR0t3vZa7XiPQC1S6yUJMm1gKVUlGSBVkZqPgR8yv4HOi/DyDLDOAbgSdF2nnzq65i0Dx3UHOguOw4LwUd5qOjo6Ojo6Ojo6O7lQuPjF550D3CLdt3lnQxZ+pprCrwf6hrtrfxXnWhZ0q59x0v8GF3ZVzJlyB9kwn6prf93GJb4h79+0OuLBwaTf+xekN7pn+bnxdX9CFkw65xjuVdlNVp55Oe9Z9TjHkqqTrNjtduL20s/nxql/X7uQW9TCzXuc6qg6HMXGgA1/LMAzDMKfMC7lhnEA=',
    'inn': b'eNrtlzEOgCAMRUkYHD2CR5XNm+kmR/AoXwd3OzSWwHvzCyS/tKEpAXizyCDNevi0VsniZY3qZW0qBm/SEeTVkHuzv3d5nuef8970O7Dm4t5HxdpHUXU7u6hbXH5tz6F+cq5D5cx/Aw8Pz9dLVu9dftglAQAAAADgL26LmNsa',
    'coast': b'eNrt17EJhTAUheGIhaUjuIqDCRYOphu4ghs8Oy0kx1tYmytE4cH/VxG+JlgcEgI9qJdm6aikaMfpzv0upxxOOBwOh/vU9dndOG+O/chdIw3Savfe7RhS9yid+2ZOD9yS+B8Rh8PhcP/vusLn2lBPDhfty7MzMfV+u9zhdLtzV7/bciIiIiIiolc6AVuVjUI=',
    'manor': b'eNrt10EOwiAQBdAxXbAx6RG4gieQo9Gj9UguWZCOGFsXpmE+hsYY/1+/UEqYmSBSMi5R51Gz6iy1rC6ZLm9uMl1dvCWY2k/O3p/P2H+szjwXvzQ4b7tAt5tItxs9wgH1obnJ3WKqF6+mkBq6wSVqHcQUkP2dwP/YXDYdds7fcgMd3cuNsEumyw3OlX7QNv3rsddr2x/iWs6P94/uN+o896xzccBcTeFWpn+vfoB+95g6Zz+g+7e+0XeuovMczvbet9Zz4P4G8H0k4HtLrqA7g05Q50EnI+geS9LRlRsDu9TVPW+/MAzDMAzzce7huwkG',
    'tea': b'eNrt17ERACAIADE2YAT3n1JqC++gsjBfZ4GP0JflPrq6xXEcx3Ecx3Ecx3Hc2HW/W5IkSXpQAVYiftA=',
    'loft': b'eNrt1ksKgzAUheHbFWQJLiVLM9CNKW6o4KBKDacO+gho4w0+guX8449ckkCIyFwXoEQDjzFX4I6H0KW668uZ9U5sp3O5sp2KTfbrlQ4buPDe6Ojo6HI6c5yT0Gnf9OX1oJyb5gqdq+j+25kcrqSj28W5o12N4eP6n84Gro04jO49F5G5etekuYpu1fklOb/obtG/w9c5pRO6nV2dwTHGGGOMsZP1BN+3J+I=',
    'keep': b'eNrt1jFLw0AUwPEXU8hS2rjp0hQcHG1xyVaK30O6ObqGDk22rrr5cQ4cMmZ1EDxc6iDUzQzHnX6D/AWLpb7//OPg5d1BRLTdFk+YSx6Yu3hm7tYw1zjmMp8iF/wJYVHwfebcgLkWuteEzfEuFWDzjO1j/vKUE2eaaknGkJuogDewJCj//jJkwUu5Qq7IHj0ZeDW8dzlZW3K3Ahcm8ufTogecOxvLgsx7KfLRzU6Lo34KXDqR0TFwYzEjabtdL7LXse92g+lbtiYusmVtgYvbYMB5w7WzNXCz2pZNAHfZuEDconFhS877K7fdd+fVqVP3D9xG3YG7Sp26vXefB+BmP3Lgv3jjS/LONU3TNE3TNO03+gIQPMaK',
    'tower': b'eNrt1zFLw0AUB/AXo3QQGkeHwhUcXCsuCurp5KZfoVtH+wGkKbiro5N+BcduVhG6tR2d9LDSrEGHpnD0jEln379wWpH7zz/eu0su7wiRyzdp2HULjSrkansVhHnR9Rbi/Oh5B3FB1IU2IkZDqG8wGG5D9c4eNpuAk53Xdcj14kPE3UVJoQ885psoEYh7SV0LeB29QSJLwGnx77U8512FPC27vFuJScsXYB965xRykwbt3vAP2jNmsSQhVywKyB2VRRtxjxsXwEEw5m2tU+ZdaNSyqiL1lFAr7PLS9cVidMkel4MvZ9j9+gNjEmEU4hToYsAVorRvYGLICd4FqdOS7zuLm4S8E7lj1ydqP+ISdqpZdqFlZ8D9mtnqJexXPpvj1ueDrjAnJyw7OScn5lQvdz7oKMTeGwl+/mUu4FzQ9NO5Rj7rTHpUNRHvam1f71OFd+kdU2cvt2y/7DCdOl0FXdgm7PtQoEtANyFwHjRB17bsFOj6oLsFXYt1J6kzrPOmLv7jjr+PsHpkjjOnQBf/tgvB9U0dga5sy8nMTVgncsf/hYL1lnLHTiwvd/z/R+a0PRdk7glzyRXWd2zPZX3Hq5j72LLr3kH3WkecDgm54Qy5uLi4uLi4uPy3fAL2c2P0',
    'shire': b'eNrt1rENgzAQQFFbFC4ZgVGyWCQYzaMwgksXli+JA6S8j+QICd2vn5TcxQE7Z1mWZV3Rk7GHZMK8iCzAjW+X0MeKFODkk86G5qLqQnOr6qbmMhqDDDI3V9m4+sB+cxGtRR84bC6BX5csZjrpClqzvsBZ2AKp25ly9P3hYhc3HG7t4sLhUmeX0XHhrnRx02lXL3KCjv2N3GLufm76n+vyPxovcgE+D3q7AT7/qPPYxQG9+Os+jOLi/iUTu6Fip98Avy9/6iJ0Sz/n2c24uerYFbp0dhm6BN0K3QKdY65Cl6FL0EXoHHMFupU5tBXLsizLsqxfLyiuvK8=',
    'elven': b'eNrt2MEJwzAMBdCEHNpbR8goGakjOKNlFG9QHwMN/rVlnQqWXVIohf8vOvhhybolw/DXuXY6t9rnt3I+wjfuCVIu2E024pA6a61lQpS6APZ4gAzotNYyA1uu0FpL6udlTNgPTv2CjFlqNel8l7XAXEzud5TnmIvJ/WJ5julyP6iL9vrELVpNt8qzTZf75QU79S2HhpO5vLrtvHPFjV0uqPPnHT5z01fdri7Q0dHR0dHR0dHR0dHR/cTl77dnp+u9Lz5Mt5Tv3nTfvfHjgmEYhmEYhnnLCyHLAYw=',
    'winterhall': b'eNrtyrEJgDAARcF0lo7gqo6WURxE8rUVrQyKwl35eKUAAPxBsh7DmLTzNiSZH/2mvVx/1efz+XyvfovP1/O1vq/e+gAA4BM2YnOFFA==',
    'bedchamber': b'eNrt1rENgCAYRGEJhaUjOIqj6WiO4giUFsYTcYGLQRPje/XX/NdA0xDdbvBY0GK5Vqvleu2WG6XJcZJm6wxZh8TsknWurIO77DZrFlnDDNmpohtPN1kzW0ObLhS3vO5icQn3c9cWt+JwOBwO9wkXH3H13tXrQ+l8yImIiIiIiKhWB1OatYI=',
    'penthouse': b'eNrt1zEOgjAUxvFOOnoDuYixR6MJF+tRSBxcOzIYnqY2qND2fSYmivn+I/wCLQzwjGHsq1kPOulBh8FGRALoZACdjKATQZ140CmLfLj6vZ9d7Um+OLmArryduSutcunyG8+47AvPugwsOIu7PeAG1LWO7s/dkY6O7sfdbqXO0NHR0X3CnXW3DbfDne42xoY4xSku1d5PnzDXG8x51cUFdi75+H9fdtN1ozuU3GimjS/niplLnydXGYPjUNYoI6mtDm/vj9+MMcYYY2zNXQHctrwS',
    'brownstone': b'eNrt1UsKgCAUQNEnDhy2hJbi0tyqS3AB0VeLBpUvECK4dyLCQdQCRa7z09og3TZOUXA4HA73S+deuVEU7nattb4486h2l8osxAd33sKtc2W0lfNmlKr3t6S6547/D4fD4XC4+rsalG5bU+dMYyetXWjsfGNno84d30/hstU5IiIiIiL6tBkwPPxm',
    'executive': b'eNrt1jEOgkAQheExFnR6hC09xh4NjsaRMDYUk33CQmED80i2MXl/I8UXyUwoxszsCcwAPkDpYce1dnfS2Y10ZqyzTLoFcs7SO97LPk28v3H97eCnLi3DTnWRscNcH/sSOWwidsAQbWR32zSE26YhHJx0p/DXFTk5OTk5OblDlylXHpzzeojFblqPIcKN9aiknDFuIF09rWLn++VJ/V9rlxo6f3HfiyfSZc7NrGv83uauv+q8jctX3dmN3wX3ulJKKaWUUkqp/+kLFLfVgw==',
    'studio': b'eNrt1jEKwjAUxvEXBd30CD1KvVndOrq6eRxHD1HQUcTBCDWvqFAbTdpPqCjy/df3IwRCSEQYY+ybjbXb6K1WkmhdjAzVL2Qyfe2JTDVS50Ihp3R0dG+7PejWPbscc3MDOXcdAK4UkyLOitlA+yv1BJ7HGXQuA893BboCdIee3fHHXfFZd1lgzuaYW5rIg7nzncgkA1w5k1HSHKf1DfacFRk0nUvC7v4FebRtcYwxxhhjjDHG2B9WASzzag0=',
    'captain': b'eNrtljEOgzAQBO1QUOYJfCQST7Of5qfwBEoK5I2is1Eq3yFdlew0bkYIFm6PEAghhJDfJCKbvAmb0TuM3mn0YPJm2B6ke7GqXpFzfNknJJhF9JG3f87V6CUl7wUSdFLy7h6UvJcmaN4qQgSql1flNcPFS/e97OTB4uGeF254xeA9FC9+3Z+3l8djbsrZ25ubFx299t1DqbU+b6rX5rcGJefWB+N5w9VDp4uXrv47tPkt0m+71kNZgty0fjbtr6nn8VIWg3FvhbXwp4EQQgghhBBC/ow3cfADCQ==',
    'conservatory': b'eNrt1zGLE0EUAOD3sheWg6CilQgmeAiWgk3OIvGw0l9ge9jYqVh4Nu4ELCKCtlepf8AfIIJZq1whaHkoHlGLszK7F/E27mafm5B4N5P3NtMIgvuKa/Ldmzczb2Z3AYoo4n8L/GjFfNy3YZRg14KpZoLVxcyjboKdhey+R2GCZJGO0gbeXKCONmmX4qfYz2eN07Tbp9EOvMtldz6dpXF8h9z6TvTDmGif6Cd6eZsVU7xP/Szfr7x8Sw3Pi0eTcaO8dTlHz2Yub/1wQK/HJs0WMIJLsnOpQ9OIwOWRc/UuPpm5OABpHiUVgzvL5mMq1ecjYXNsOpRm/yA5p4ejcQNksQdVEh0ETgoTtjnhosPj2U9Z9CZ/RbcETra0NFTTuYj56k72UzIubaEDNZ3JxKV8eVuZQ6ID94Ff5qHjAx12Ib9+AVRQc2+FLnBIdz2erQ4Mx9eH2aHQ3WfWuXNuS6iODJcI4xoONoRxzXz8PemMKD3spNPmRDHpLhD2I9QdrrGurNBwfH2Vmule8AWufDWcNJP1RHexfG/Y5DsGZOmquuPPB9RMx/cBPIQjNq50Xrm6+8bP9ZpvuG3e3Xvv6H1Q510UoJ6P73scDh7o+fh+Lg/DL7qLhHHre7oT1m8VN636vo5tm3GhjTv6fCO7vpLynUS9T6HJ52q1DMc/37D9xnDIO7U+0p0Sxr1t3Ae+MNmXhuPv3RIsG+eIdy5c9vR8t/h9g+tdm/111Rn9vMEyP43nV1Kb9YOeY6xzWX4/0FxF7BZ9XR5bPd/E+2Wu/6RYM54zF63qS4Tza9aXwA2rfJHQL3MOA+F9bUVzQ+G5ZdYXSveG4X7AtuAu2J2POSfFKUtn9IESX+0NVxPcI8t8r+wcxpb5bB1sWDr4q66lcj/wDvKp3I+8xfv7J5qWbvL9a+mKKKKIIooooogiivj34zeIncd1',
    'crofter': b'eNrt2LENgEAMBMF7fUBICZRCaS7dIFEAS0Lw2o1HutRyskQbdM3YydzeyI1mrpi7V4mbzVwxdzRyz+q7K51uIdc6nU6n0+l0a7qh031w+H4OdaEu1IW6UBfq6D8iM2ZmZmZmP3QBw8wGNg==',
    'linen': b'eNrt1rEJgDAQRuEYwUWcRFxEcRFHE1zEESwtAidqZ+MvnCD6Xv0RCBfChUD0QLHxdXm7iM56yXWWRGeT6Ex1s+iEqxwuic4G0SXcydWai7mvC6XoOl8XPzIPHG5/z39z6v/i7ZjHu9yIw/m7Qnx/odrd9fKeSadtTtrviYiIiIiI6FYrk7PQxg==',
    'ryokan': b'eNrt2EEKgzAABdGELFzmCB4lR/PoX1yU0lLqgIKgM+u3CAQCP6XYjZsZ60FsCnItyG0MuBrmwtzC3Ahyc5DrQe7NsnMNxLUgV8NcmFuYG0Hum2XnGv67HuRqrnFNp9PpdKe4SafT6R7qCnU/ntTje+HzAGftstcogPt3+AVgZmZmZsZbAYcoH/E=',
    'mariner': b'eNrt1bENgDAMBVFTUWYERmEzYLSMkhEoKZAMiNT4FxFC6K5J8yTLTWxGdNZ5Fp1vonNfRLeqrnfVeRFdMPx2yaO1cTgc7jtuF/+/Z2ez6MxG0dXpgZvqO5R4j6zfD/0u7A1dwuFwONyr/+7l2twPIiIiIiKin3cAh2O8fQ==',
    'piano': b'eNrt100KwjAUReH7eOAqBNfoBsTixuqOOsyg9ClCx73QQAueM/5IMsgPkX5lVdai7W6eC10slzVGzY4ryXPZ5LlqpvPmfdluweFwO132dGGe85hk3lffSa9d75fejn2Fw+13Ybu5s2ummw5aH/sFd/J3f32q/8fF4Ln74P3z3t54Gc+HiIiIiIiI6LR9AJgBdjE=',
    'newsroom': b'eNrt1jsOwjAQRdFBLIylOUvzUliCSxdhTBCRnCb2K4wI5N4qxdEoX8dmO11KbbL9cId1s0muNa26aJ1eKFm/heX3UWi79fRDKdpUwa3XYqbdmSYLRXLb54arXX/Hueiy6JLo7qKLoptEZ5rzwW4e7PLJnPye+p98l0dfD3C4pcfgee7fWSeTtLcS9oC3/t9tQ6MRERERERER0Wd7AmuaO4A=',
    'chapel': b'eNrt2LkNwzAQBVEaDhyyBJfi0szSVApLUMhA0LdLGAGC5GMmfmC0WGBZipkdXO3MPcLcM+zBZBB2SVbirkmoa8Dd3m6CrkM3QzegW6Bbd3bZ2zXoppNc/3AHBqv+oxs6nU6n0+mOdPctbtbpdF/rGtsb6DuCnfulLsXMzMx+vhd9PPdG',
    'dungeon': b'eNrt1jENACEUBUESipOBVKwi4Rx8LLwKEjJTr4BtDYBT5sqyWllWf5D1utN9Op1Op9PpdDrdoT/NPnuEHQAAPG8DhfIhvA==',
    'observatory': b'eNrtlrENhDAQBA85cEgJlEJpuDSX4hIICRDHG8iZl6zn/7UTjxC3Bt+aCSGEwAwb0jr3QrzefSXe6O7Ee2me77VQvfnei9VbQCrV29gYZJDp8BIaFwzcnV5BsYBg4ukt4HQrK/Q2FDPwzpjvg6bedHkJehkdG/cKOt723ow+l/be0saLT3vrZ73+y734K16j7yA87c1t/vO3vdLmXsMevXepN8L7nnoD3DN0D1Ivwv0b4D7vYD8w2DeuA8mwNyXWwxzVTtTXIorvCgb0yWPgbKxQJkMviPqzwT5ugT1OCCGEEEKIf2MHvyYnyQ==',
    'jardin': b'eNrt1jEKg0AYBWGDxZY5gkfJ0XaP5lFyBEsL8YUltTCIkAgz9dfs+xEchptXoHvOzL0W5urGXILYI2nEjckbPTdBD5mSFc2SoAfXZGezsGG6a2i+ZEbzoQFLdwuaGbmpuxW6DZ3jUle729k5sAs72w/c+HXtKld0x5+HTqfT6XQ63Qn37/85ZmZmZmZm9+8D6CwanA==',
    'desert': b'eNrt170NwjAUReFEFCkZgVHJaB7FI1BSIF/AFuJP8btAGqRzChfWN8C7w7Bus+nkOrlOs+kseHVKpjNgc8qmC+HN6WC6AN6djqbrQpnwyelkumX44lRMtwT1nuvSyi7jcDgcDofD4f7RlWG03OV7Mly9W/exq+f/Lnb13YaunfRT6LLp2ibbhHfx96509uoY7opH19tmyZytxrT8yBEREREREf3aGXIfZRQ=',
    'bakery': b'eNrt1LEKgCAUhlGlodFH7pUbHURb2rtRNsQ58wdyQf6UAHiq9Ei1jhHolroFujxGqCvxrul0us+6+n5Xr9elzdi/vF++O+Ve/0qn+/OuRXfj1BMAAAA3HT7ucIk=',
    'parlor': b'eNrt1sEJgzAUxvEHHjw6QAuu0VsWKySDFByl2aTdwN5qsfQ1Uqt4SPJSDEL5/ucfMRoTQoR+rrQyp2Su0leRY5krRE6JXN2wwNUtn5nKiKt6HpyJOR129ePmxmKOup4NcYLj1ZyFy+/cLzA6do6TnF3TFawkzu2jA4lcFx5Pj4608ryvmd3Jex7Mrn+G9vnkaPd9D8/+1YY6qqf5lbHnRtctzfFqzv6pY7j8zu2PsNM53MU5U4Vd586Cxj/e546RaX5yt8W68YYu+l1yOToqgfNeYZfOf9NdOrORo4hrhe4udJ//WfTcwb2Czt3WzT7mEEIIIYQQQgih9N6jTCNU',
    'atrium': b'eNrt1jEOgCAMQNFyAq/M0TyYCUw6OqEl8N78kzadGgEAAEMd7VZfuydr559d0el0G3VX5HTT369uNneV/XQfdll/CQBAjg5IBnQM',
    'libraryhall': b'eNrt1T1Ow0AQhuE1RkpJTRVxA6BAQkIxN4FrpMJHSEmByFUsucgRKB2Jwm22MisBy/41VPMWW87XpHm0OzM7VozRaDSa/7mG7n6AzvfQjQhu/eiZm313JPcGZ4/Qyc1chvo6J7vtDJ3H7oPUF8+7RY71m91PtfMa2K9poDNmjfoI+7xG/Q6xSNE5P34bswLu02+e5SZcmt+X6Cycs/UHNL8b+B52gc6PT6S+MD9/B113eunrzYU63C8/T3ZN3JfgdvXcjFzZF8mZqzyXnfz9tuTemHPg2tNj/JGd9eiPq43v8SB/l22e8y9wac6vyDnZWezSu70J7qzsn+RWwU3QofNcrA+5mbiLMr93yVnsRuaW1C85b9pYeC9wLte3l/4DXd6Daq7s1b4XXepDdgt0ef+q3euKG+BcarmyV8yB+sL8JuToeXgu+N1qOo1Go9FoNBqNRlMxf9II1ng=',
    'fjordlodge': b'eNrt1jEKxCAURVHDFCldwizF7CxbTplCfCMpEghBHyEww3BvYXUKC/0aAhERERER/WzjUpepy5JWww2Sct/FylS6bpbjRslxSY4bdNRwUZab5biX5Li3LCdZLjmuno2vuOi6FYfD7S486Mp9d3nPXbd4rjijueHO87m0n6x9SOf+kxpNt20h8wUhIiKi/+4D8bf/Sg==',
    'palazzo': b'eNrt0jEOgjAUxvE2mLAJoxsM3qO6cQSNl+AGkHgFJmfvoYkHsQmDKyON6JNGnfuGBgl+/6XLL2nea4VACCE0meKSxaRpWS4wHcslhlgXK0NnjiNDjVu11rXSJQOS1oWuUSLa965LyDUsXaxTrpETqt/OMbJiuoJuvXsWpEfuGl/usxftx/kuDEut83wecf+B9uV4+1Mjd973cq3v5tGpkx72XjWR94DDv//Hf4/3GGrPv3kP38mD2GaLSixTp9tlm0ocU0/3CrGy58xN15mIOQ4hhBBCCKFvL5r/Fno=',
    'aerie': b'eNrt2K9Ow1AUBvCyikEQs7hpHBJDWslLkOCQTC5hS4uagfAAvAgOlolrSPoKJSNMdg2C2+y2h9N2W6bu+cSCIPfTv9zm3p5z+sfz6vgZVR4QdhSD7g106Z7dF+iyGHTIRhJ2S8D12Gngul12wB3xFTsC3LR28kb8z4idfNL+os9OA+en2BnA5aAzEbsYuG/9jMoUcIqdBlzOzgDO3FJJSF112cWAm7BLATdnt0T6iJ1G+igoqUT646kUh0Lj5qXYxI3T7JaAqy5IKpnG0SPoUtBp0JkAdL0V5Mo56ArQVXeYo2fQTUGXa8zpIeaKE8+7trmkdSsegUNpjteO628kzefa8T7GNjfbcZbx679FmFuo1hnBZRp0zZxs3JXdzbfrhVZX3azd0O5Ird1IcB8bJ9TBog/tg7Jv7LpZNcbWo3fkXJq5ga1ngsaJ65mf2g1CoM+1ve63/cvuEOk3dpeIe/G8EHB1vw0QB84N5/6/OwPdKepCzB2H0vt4645shb/z/DiwubhPCeJ8mink/Cb8XRYZ0XVUPZ8fZDdp5lBeSC+UraPiXHD3r9v5Yg9WLx0v2rMLsDpVrn//yqn180P+bzEG3YgKySX1/w1jrEOo7XP+ih8R8msAd+M9r+fi4uLi4uLi4uKyyS+z2G6l',
    'kyotohall': b'eNrt1bERgEAMA0EzFPalQWmU8p2Y3AOxHeymulwRAADAUCufv6HYn9mRPd2p0+l0upFd1y/EVbvbyQMAdHoBviEQkg==',
    'hacienda': b'eNrt00EKQEAUgOGnxNKRXMVN2LmWhZqlKziCG1AkLPSeaRrF/22mqb+ZJo8IAAAAEEA5H0avLumNXXfe1aduunbNumRVqM5tq7Ezn2d9h9ZJ/ujecN1AF6Xbvkdq7dR5Edu90n5xXsqXukLr9p85Xud8ukKbK/W8+26M2AEAAAA/tgBofDQG',
    'longhall': b'eNrt1bENQFAABuEnCiUbGMViEkYzihGUCvFb4SQvkchd/fVXipmZmRlrgG6G7masCXNtVuS6bMj12ZEbsTuQm3JWdQt21y9ccut0Op1O99ot2NX9lpmZmZnZJz16kJ3h',
    'boathouse': b'eNrt1TsKwkAUheHrg6S0DSh3XIJVEJRxW6nUZVm6lCwh5XRmUtr94OCL8xepPg5JGBKzsjXQbaBz6MIduh669NVuHtKWuMrTHr3m0EXm0oW54XQFj5H3iKug88mBkxB9jfaiezogF25gb3me7s+gA3uxsGu9hnsz8l6ys47tWQOdEXeEroUu5s/Virh8WUBn1IHzsoPOyjqlfrT68VT/ITfIycnJycn9oXvbf1UppZRSSin1eiMoNRmg',
    'musicroom': b'eNrt1iEOwjAUh/EuE5M7AhdZMsmpSDkaEseOgJxYoLJirKQo1Mr6+paQfJ/4q5975hlDRERE9Md1ITaYuNcVd/o418Qdk84ff3PBbnFT2vWl3GubCxrusZ+rNN1T7mpVdxa7RtVdxK5VdXexO2Q5J3Z9lvNiZ7PcXNgtYhdwu7jSd7Pzl7st/EFERERERJm9AQQivw8=',
    'riad': b'eNrt1rERABAQAME3+u9RCUIZmY/Imd34CrgIAAA+VebWb13Nbuh0Op1OpzvIrrkMAACetgBqKg0q',
    'snowbarn': b'eNrt1jEKwjAUh/EXhOItegOvmIig18rmNXoGpw6lz4hOtSXf0FLE/zdkCD/SZsozU0r9cyEx5nkfl2zl78L7Pmzd82ZdzNB97S656fa8c5/C0NmCc3A7h/DtRujq8ON8gG7cybmcnJycnNx27gxdcPhOUxeRG6DrofM7+L8uuN+Ay2W5AJegy2UYO1B3qrj4ctZem7orc1ybmDtW57AIp1ullFJKKaXUz/cEezwxCw==',
    'comokitchen': b'eNrt1z1uwjAYxnEHKoUJV6rUhSGH6FKpQzhGR47B1KRLuRZSL8LGmpEhwkQRonYlXv+VpGpA7zP/5I/HOAnGaO4yW6QSVxFmnTsCVrgm2/icbar4nG1qNFoTNlxsgdnFVfG9tjmw5ckNTn+cuJHUcyXahrzh3HM7tF25GI9JxSS+q1ktUoF+LVKBNnAlqk8qMO/kdqhmqWjXyR3QcQhuGrq6rwuP7foBU2e7OdfXZX/sSvSzul1X3I/LmTtCt3ksmAu6vuq+UuQ+ms8HMu/arB8K9kZ6hs5Sxx7k4VUaYLx0YJeoi79C+vb8CsdbGfNC3LuZvDH3tGDzLtDzYGnsHrpv5uafGXKz4IJILkUu/Dbp61bQ/b7pJfzPMFKXjdzlA7v/2sdlhVF3/ghATqPRaDQajUajGV1OcCmw0A==',
    'comobath': b'eNrt0zsOwyAQhGEiCkofwUfx0czROIqPQOkCQZokPCRGI8VSJGf++mvYXYzpc+XVaWDb22XsyiePmK3uQG6pLiK3VpeQ26sr3DPgQ2zrwENc6yL1DLiRrXWJey7aXCnUgx+9C9RYwGBc7yJxBdCtvTup8YEB7r3L3PjmlzU6T4156uzoAjXm6UJYt4wufufW0Z3U2niXqPXyLnPrpV3hzuB656mzut4F6vx+5w7qnO/jIvUt5eTk5ORu6ZRSSimllFJK/VFPT4UJZg==',
    'alpinekitchen': b'eNrt1zEOgjAAheFqB0aO0KNwFW6iR9MTeAUTBlcTFrcnGhNhoP5DozV5//wlJbS0NATn3Eo9UlFnwnYiLmnq+nlIEScRl0RcIxE3Z+tuoTKuLewidI/JQq6FLlDXQLeBLnTo/e1nqyDnbtDpkH4xv3Z2dvU5ut8vdquM2yb4fCfoLoXdaPeXbijsjl3p85z/172/Ozu7ql2s3L0OJuCeEt0Hp0sGdM4555xzzn2nOyChPow=',
    'alpinebath': b'eNrt1zEKwjAUxvFIV7VH6EWF9giODt7FDo4ODg4Ogh7BsUPoE6xiq2nyHyIGfN/8472EhubFmH/MHLqihU6EOqFOqJMKujB8uCB8OqmhC8CX88Oekwt0PjhwHjh0coVuFL67MfjhpIHODR3OCV1OLHSOim5nI7s2GZerS8udmZvDetOSuWzD3Az2ncF6RZn2uS/U/dDF/u/Ce6GlbgHvI7g+28StJyfodpEd7buGbgXdErpjZEf7VtDtoTtAt4383Zi7sHmtjjtPVsy1cI5toBudn62ZBFfXOZMFWeeM8e6h5+69K//7I/wo69w1cdck7mziDu0jZ8dFo9FoNBqNRqP5cm6rqNIP',
    'surkitchen': b'eNrt1jERwCAQAEG62EYqEhDAQEIM/Bc0zOzWJ+BKAeCIkcuetWW7rSW7bSS7X012n57s5uFu6XQ6nU6nu747/Act/peR+KEa/1WPf216YAAA4Eov61Igfw==',
    'surbath': b'eNrt17ENwyAQheFLRckIjMJaqYxHczZhhJQUKJeks3138SkhjfX+DukTSAghIEIIjYnN+poF2/HyRxfh4ODg4ODg4ODO7jbvTttVOqmrOhZu1h/RwhFdPO4R+eZyie8e1zM3lyvcis/1kU5d9AdXXS4wjXczUTpwVKg09SRKt6hnVrrVKH1w0+7HmQ13lZ/T7HTvvXK54HSvCXdu0l3c3Gq2C986hBBCCCF01BMyobBu',
    'kyotokitchen': b'eNrt1rEJwkAYhuE/BJLSESK4gK1YZBXXEDFmA0ewcABXsEvpCidiraU2RisLtXjBw/zI95Ly4XI5cpeYKaWUi3rta1+45pOr31jeBuZOIe542E0iu8jzWzCXLYPv+ZVwPOo23t8rOr8tcumRjWfWh47tXxtCN62ZG4eoLh0wl6yh20MX2LqkV3huFPB5i7j7KBtBN4NuDl0Fn6Nyvn/du7Pz+bHzL7/B/40LvO8Buga6HVznVVcudOIseVzwe/Ss/Ddnv3VKKaWUUkopf90BPjBK2g==',
    'kyotobath': b'eNrt1kEJwDAQAMFzUim1HkkVEK4VkM+FQChh5r0CNgL+4HoHvdjlju7W6XQ63WzXdTrd8d1T/KtW7IqfmEsdAAAA8AHg7QAR',
    'pariskitchen': b'eNrt2L0NwjAQhmEjEKFAMhtQsgaMQkXLBgkVdCzAMKFBlGxAWhokOgdZHOJPiMZ5kcxPcV/9yM4lJ8e2MZovJcmgkww6Qc4Kgxcn1Al17usuebg2dNZDJx66MLRPF4JJbp8u0BOJuDpz4mvA3fpgzJzk0Dnu6tA1DZ03S+HzFV3D6nAmXr3q1H3MsT4toXMpcws43gy6zZQ5b2EdLebyDnPrPnO7Aq4beWS3hG4P3Ym5dI5cOWLODSfIHdE+wgZf34vLoKPz9qCTBnK+hOMdoPODyP23gm5roq5rtE9/5kT3Eep+99/3bD34y3Pe2+fBKle1sb+ncR2x2hl1gS/not5cFHq9pNFoNBqNRhMnZ5gNsqY=',
    'parisbath': b'eNrt10EOgjAQBdAhGNnJAYxyEz0aHI2jcIQuuyAdi2CiUPCHVkvI/AWweCGdtgwp0Tg5m5SZFZG92mdD7gyOqEBcZe+AayhlwClKGHDU19A7nnFF5+6I032p35x51fDF1Zgjun26aoZlBnIJYy4HXbHW1TtxzU6c2rjTO3FtJGc27njrrork6kiuieRUJKcDu/ZPrh05E9ixpxvX4d74Hq4O7JrATgV22sflU+fcWBnozlPn3FiX9Y7Bep3uCroTOL5Y7gi6LPD6wq5c7bSPy3/vlI+bnMvm3HA6w9zzQ8YclYv96n2lMZeAjlBXLvXnH7ruH5gAzr4RdP3kVIDrBgk52+gwRweSSCQSiUQikUj88gASG1qW',
}
