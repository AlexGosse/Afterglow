#include "menu_logic.h"
#include <assert.h>
#include <stdio.h>
int main(){unsigned n=0x00808080,v;
assert(!pad_to_keys(n)&&!pad_to_keys(0)&&!pad_to_keys(0x80000000)&&!pad_to_keys(0xffffffff));
assert(pad_to_keys(n|0x01000000)==KEY_SELECT&&pad_to_keys(n|0x10000000)==KEY_SELECT);
assert(pad_to_keys(n|0x10000)==KEY_LEFT&&pad_to_keys(n|0x20000)==KEY_RIGHT&&pad_to_keys(n|0x40000)==KEY_DOWN&&pad_to_keys(n|0x80000)==KEY_UP);
assert(pad_to_keys(0x00801080)==KEY_LEFT&&pad_to_keys(0x0080f080)==KEY_RIGHT&&pad_to_keys(0x00808010)==KEY_DOWN&&pad_to_keys(0x008080f0)==KEY_UP);
assert(move_choice(0,KEY_DOWN,1)==1&&move_choice(0,KEY_DOWN,3)==3&&move_choice(0,KEY_LEFT,1)==0&&move_choice(2,KEY_UP,2)==0);
assert(move_choice(1,KEY_LEFT,1)==1&&move_choice(1,KEY_RIGHT,1)==2&&move_choice(3,KEY_RIGHT,3)==3&&move_choice(2,KEY_SELECT,2)==2&&move_choice(2,KEY_DOWN,2)==2);
int s=0;for(int i=1;i<9;i++){s=move_choice(s,KEY_CYCLE,1);assert(s==i%4);}
assert(parse_title("a=1\r\nhomebrew=af1bf516\r\ngames=DWFA","homebrew=",&v)&&v==0xaf1bf516);assert(parse_title("games=DWFA","games=",&v)&&v==0x44574641);
v=7;assert(!parse_title("games=DWF","games=",&v)&&!parse_title("games=DWFAX","games=",&v)&&!parse_title("","games=",&v)&&v==7);
assert(parse_autostart("games=DWFA\r\nautostart=5\r\n")==5&&parse_autostart("autostart=60")==60);
assert(!parse_autostart("autostart=61")&&!parse_autostart("autostart=x")&&!parse_autostart("autostart=")&&!parse_autostart("autostart=100")&&!parse_autostart(""));
puts("logic tests passed");}