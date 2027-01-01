"""Rectangles that keep their setup must be drawn as if each set up everything.

Random lists of rectangles, triangles, state changes and foreign drawing run
twice on the host: once as they are, and once with OGL_LeaveRects() after
every rectangle. Each draw has to see the same state of the graphics chip.
"""
from pathlib import Path
import re
import subprocess
import tempfile

from n64_modes import GFX, ZIG


def types():
    ogl, tex, comb = ((GFX/n).read_text() for n in ("OpenGL.h", "Textures.h", "Combiner.h"))
    return (ogl[ogl.index("struct GLVertex"):ogl.index("extern GLInfo OGL")]
            + tex[tex.index("struct CachedTexture"):tex.index("extern TextureCache cache")]
            + comb[comb.index("struct CachedCombiner"):comb.index("void Combiner_Init()")])


def parts():
    code = (GFX/"OpenGL.cpp").read_text()
    own = code[code.index("int OGL_rects;"):code.index("static void updateStates()\n#else")]
    rects = code[code.index("void OGL_DrawRect("):code.index("void OGL_ClearDepthBuffer()")]
    h = (GFX/"OpenGL.h").read_text()
    clear = h[h.index("extern bool OGL_triangleLayout;"):h.index("#endif // __GX__", h.index("extern bool OGL_triangleLayout;"))]
    return own, rects, clear


MODEL = r"""
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <algorithm>
using std::min; using std::max;
#undef max
#undef min
#define max(a,b) ((a)>(b)?(a):(b))
#define min(a,b) ((a)<(b)?(a):(b))
#define __GX__ 1
#define __LINUX__ 1
typedef unsigned char u8; typedef unsigned short u16; typedef unsigned u32; typedef int s32; typedef short s16;
typedef signed char s8; typedef unsigned long long u64; typedef float f32; typedef double f64;
typedef u8 BYTE, GLubyte; typedef u16 WORD; typedef u32 DWORD, GLuint; typedef int BOOL;
typedef u32 GXTexObj[8]; typedef float Mtx44[4][4], Mtx[3][4];
struct GXColor {u8 r,g,b,a;}; struct gDPCombine {u64 mux;};
#define TRUE 1
#define FALSE 0
#define G_ZS_PRIM 1
#define G_CYC_COPY 2
enum {CHANGED_VIEWPORT=1,CHANGED_GEOMETRYMODE=2,CHANGED_SCISSOR=4,CHANGED_FOGCOLOR=8,CHANGED_TEXTURE=16};
#define GXcastf32u8(x) ((u8)((x)*255.0f))
"""

STATE = r"""
GLInfo OGL; CombinerInfo combiner; TextureCache cache;
struct {u32 changed; int hack; struct {float nearz,x;} viewport; int geometryMode; struct {float fuls,fult;} *textureTile[2];} gSP;
struct {u32 changed; struct {u32 depthSource,cycleType;} otherMode; struct {float z;} primDepth;
        struct {float ulx,uly,lrx,lry;} scissor; struct {float dsdx,dtdy;} texRect;} gDP;
struct {u32 width,height;} VI;
int hack_dukenukem; static int *GetGameSpecificHack(){return 0;}
#undef SetConstant
#define SetConstant(...) ((void)0)
// The state of the chip that rectangles change
struct Chip {
    float viewport[6], projection[16], position, fog[4]; u32 scissor[4], cull, fogType, zcomp, desc[32], fmt[32]; u8 fogColor;
} chip;
struct Draw {Chip chip; u32 kind; float data[64]; u32 n;};
static Draw *out; static u32 draws;
static void put(float v){Draw &d=out[draws-1]; if(d.n<64) d.data[d.n++]=v;}
enum {GX_CULL_NONE,GX_PNMTX0=0,GX_TEXMTX0=30,GX_DIRECT=1,GX_VTXFMT0=0,GX_POS_XYZ=1,GX_F32=4,GX_CLR_RGBA=1,GX_RGBA8=5,GX_TEX_ST=1,
      GX_FOG_NONE=0,GX_FALSE=0,GX_TRUE=1,GX_QUADS=0x80,GX_ORTHOGRAPHIC=1,GX_CLAMP=0,GX_REPEAT=1,GX_NEAR=0,GX_LINEAR=1,GX_LIN_MIP_LIN=5,
      GX_ANISO_1=0,GX_ANISO_4=2,GX_TEXMAP0=0,GX_TEXMAP1=1};
enum {GX_VA_PTNMTXIDX,GX_VA_TEX0MTXIDX,GX_VA_TEX1MTXIDX,GX_VA_TEX2MTXIDX,GX_VA_POS=9,GX_VA_CLR0=11,GX_VA_TEX0=13,GX_VA_TEX1,GX_VA_TEX2};
static void GX_SetCullMode(u32 m){chip.cull=m;}
static void GX_SetScissor(u32 a,u32 b,u32 c,u32 d){u32 v[4]={a,b,c,d}; memcpy(chip.scissor,v,16);}
static void GX_SetViewport(f32 a,f32 b,f32 c,f32 d,f32 e,f32 f){f32 v[6]={a,b,c,d,e,f}; memcpy(chip.viewport,v,24);}
static void guOrtho(Mtx44 m,f32 a,f32 b,f32 c,f32 d,f32 e,f32 f){f32 v[16]={a,b,c,d,e,f}; memcpy(m,v,64);}
static void GX_LoadProjectionMtx(Mtx44 m,u32){memcpy(chip.projection,m,64);}
static void GX_LoadPosMtxImm(Mtx m,u32){chip.position=m[0][0];}
static void GX_SetFog(u32 t,f32 a,f32 b,f32 c,f32 d,GXColor k){chip.fogType=t; f32 v[4]={a,b,c,d}; memcpy(chip.fog,v,16); chip.fogColor=k.r;}
static void GX_SetZCompLoc(u32 v){chip.zcomp=v;}
static void GX_ClearVtxDesc(){memset(chip.desc,0,sizeof chip.desc);}
static void GX_SetVtxDesc(u32 a,u32 t){chip.desc[a]=t+1;}
static void GX_SetVtxAttrFmt(u32,u32 a,u32 c,u32 t,u32){chip.fmt[a]=c<<8|t;}
static void begin(u32 kind){out=(Draw*)realloc(out,++draws*sizeof(Draw)); memset(&out[draws-1],0,sizeof(Draw)); out[draws-1].chip=chip; out[draws-1].kind=kind;}
static void GX_Begin(u32 kind,u32,u32){begin(kind);}
static void GX_End(){}
static void GX_Position3f32(f32 a,f32 b,f32 c){put(a);put(b);put(c);}
static void GX_Color4u8(u8 a,u8 b,u8 c,u8 d){put(a);put(b);put(c);put(d);}
static void GX_TexCoord2f32(f32 a,f32 b){put(a);put(b);}
template<class...T> static void GX_InitTexObj(T...){}
template<class...T> static void GX_InitTexObjLOD(T...){}
template<class...T> static void GX_LoadTexObj(T...){}
void OGL_UpdateCullFace(){chip.cull=1+(gSP.geometryMode&3);}
void OGL_UpdateViewport(){f32 v[6]={gSP.viewport.x,7,8,9,gSP.viewport.nearz,1}; memcpy(chip.viewport,v,24);}
bool OGL_triangleLayout;
"""

DRIVER = r"""
static int fogColor;
static void clearEFB(){
    GX_SetFog(GX_FOG_NONE,0,0,0,0,(GXColor){0,0,0,0}); GX_SetViewport(1,1,1,1,1,1); GX_SetScissor(9,9,9,9); GX_SetCullMode(7);
    Mtx44 m={{5}}; GX_LoadProjectionMtx(m,0);
    OGL_ClearVtxDesc(); GX_SetVtxDesc(9,1); begin(1000);
    OGL.GXclearDepthBuffer=false; OGL.GXupdateMtx=OGL.GXupdateFog=true;
    OGL_UpdateCullFace(); OGL_UpdateViewport(); gDP.changed|=CHANGED_SCISSOR;
}
// The parts of the real function that touch what rectangles set
static void updateStates(){
    if(OGL.GXclearDepthBuffer) clearEFB();
    if(gSP.changed&CHANGED_GEOMETRYMODE){OGL_UpdateCullFace(); OGL.GXfogType=gSP.geometryMode>>2&1; OGL.GXupdateFog=true;}
    if(gDP.changed&CHANGED_SCISSOR){
        float ulx = max(OGL.GXorigX + gDP.scissor.ulx * OGL.GXscaleX, 0);
        float uly = max(OGL.GXorigY + gDP.scissor.uly * OGL.GXscaleY, 0);
        float lrx = max(OGL.GXorigX + min(gDP.scissor.lrx * OGL.GXscaleX,OGL.GXwidth), 0);
        float lry = max(OGL.GXorigY + min(gDP.scissor.lry * OGL.GXscaleY,OGL.GXheight), 0);
        GX_SetScissor((u32) ulx,(u32) uly,(u32) (lrx - ulx),(u32) (lry - uly));
    }
    if(gSP.changed&CHANGED_VIEWPORT) OGL_UpdateViewport();
    if(gDP.changed&CHANGED_FOGCOLOR){OGL.GXfogColor.r=fogColor; OGL.GXupdateFog=true;}
    if(OGL.GXupdateFog){GX_SetFog(OGL.GXfogType,OGL.GXfogStartZ,OGL.GXfogEndZ,-1.0,1.0,OGL.GXfogColor); OGL.GXupdateFog=false;}
    gDP.changed=gSP.changed=0;
}
// Like the quick and the slow way to add a triangle, and then the batch
static void triangle(bool flush){
    if(gDP.changed||gSP.changed) OGL_UpdateStates();
    if(!flush) return;
    OGL_LeaveRects();
    if(OGL.GXupdateMtx){Mtx44 m={{42}}; GX_LoadProjectionMtx(m,0); OGL.GXupdateMtx=false;}
    if(!OGL_triangleLayout){OGL_ClearVtxDesc(); for(int i=0;i<12;i++) GX_SetVtxDesc(i,2); OGL_triangleLayout=true;}
    begin(2000);
}
static void frameBuffer(){     // as in FrameBuffer.cpp, between rectangles
    GX_SetCullMode(GX_CULL_NONE); Mtx44 m={{77}}; GX_LoadProjectionMtx(m,0); GX_SetViewport(3,3,3,3,3,3); GX_SetScissor(4,4,4,4);
    OGL_ClearVtxDesc(); GX_SetVtxDesc(9,1); begin(3000);
    OGL.GXupdateMtx=true; gDP.changed|=CHANGED_SCISSOR; OGL_UpdateCullFace(); OGL_UpdateViewport();
}
static void run(unsigned seed,bool plain){
    srand(seed); OGL=GLInfo(); memset(&gSP,0,sizeof gSP); memset(&gDP,0,sizeof gDP); memset(&chip,0,sizeof chip); memset(&combiner,0,sizeof combiner);
    fogColor=OGL_rects=0; OGL_triangleLayout=false; draws=0; VI.width=320; VI.height=240;
    OGL.GXorigX=2; OGL.GXorigY=3; OGL.GXwidth=640; OGL.GXheight=480; OGL.width=644; OGL.height=486; OGL.GXscaleX=OGL.GXscaleY=2; OGL.GXmodelViewIdent[0][0]=1;
    gDP.changed=CHANGED_SCISSOR|CHANGED_FOGCOLOR; gSP.changed=CHANGED_VIEWPORT|CHANGED_GEOMETRYMODE;
    int bias=rand()%4;
    for(int i=0;i<60;i++){
        int a=rand()%16, x=rand()%200, y=rand()%200; float c[4]={x/256.f,.5,0,1};
        if(a<3+bias) OGL_DrawRect(x,y,x+9,y+9,c);
        else if(a<8) OGL_DrawTexturedRect(x,y,x+9,y+9,0,0,8,8,a&1,c);
        else if(a==8) triangle(true);
        else if(a==9) triangle(false);
        else if(a==10) gSP.viewport.x=x,gSP.viewport.nearz=y,gSP.changed|=CHANGED_VIEWPORT;
        else if(a==11) gSP.geometryMode=rand()&7,gSP.changed|=CHANGED_GEOMETRYMODE;
        else if(a==12) gDP.scissor.ulx=x,gDP.scissor.uly=y,gDP.scissor.lrx=x+50,gDP.scissor.lry=y+50,gDP.changed|=CHANGED_SCISSOR;
        else if(a==13) fogColor=x,gDP.changed|=CHANGED_FOGCOLOR;
        else if(a==14) {if(x<100) OGL.GXclearDepthBuffer=true; else frameBuffer();}
        else if(a==15) gDP.otherMode.depthSource=x&1;
        if(plain&&a<8) OGL_LeaveRects();
        if(rand()%20==0) OGL_LeaveRects();      // the end of a list
    }
    OGL_LeaveRects(); triangle(true);
}
int main(){
    unsigned total=0,kept=0;
    for(unsigned seed=1;seed<4000;seed++){
        run(seed,true); Draw *ref=out; u32 n=draws; out=0;
        run(seed,false);
        if(n!=draws){printf("seed %u: %u draws instead of %u\n",seed,draws,n); return 1;}
        for(u32 i=0;i<n;i++) if(memcmp(ref+i,out+i,sizeof(Draw))){
            const u32 *a=(u32*)(ref+i),*b=(u32*)(out+i); u32 j=0; while(a[j]==b[j]) j++;
            printf("seed %u draw %u kind %u differs at word %u of the state: %08x %08x\n",seed,i,out[i].kind,j,a[j],b[j]); return 1;
        }
        total+=n; free(ref); free(out); out=0;
    }
    printf("PASS %u draws between rectangles that keep their setup\n",total);
}
"""


def main():
    own, rects, clear = parts()
    with tempfile.TemporaryDirectory() as folder:
        src = Path(folder)/"rects.cpp"
        src.write_text(MODEL+types()+STATE+clear+own+rects+DRIVER)
        exe = Path(folder)/"rects"
        subprocess.run([ZIG, "c++", "-O1", "-w", "-std=gnu++17", "-o", exe, src], check=True)
        subprocess.run([exe], check=True)


if __name__ == "__main__":
    main()
