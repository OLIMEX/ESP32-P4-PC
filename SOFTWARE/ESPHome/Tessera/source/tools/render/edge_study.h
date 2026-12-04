#pragma once
// Host-only design study (11-29): how a rolling name and a graph end at the edges of their room. No device firmware
// includes this file. Real LVGL, the board's own fonts, density and grid; the card is a wide graph tile as the firmware
// lays it out (render_full's graph_side: the name and value on the left, the graph on the right 55 %).
//
//   A  today: the rolling name is cut hard at both ends of its line, the graph starts with a straight edge of fill.
//   B  soft edges: the name fades out over a short band at both ends (the leading one only once it rolls), the fill
//      fades towards the bottom and the graph fades in at its left and out at its right.
//   C  to the rim: B's name, the graph runs to the card's right and bottom edge (clipped by its rounded corner) with
//      room above its peak, and fades in from under the name.
// Every fade is one gradient rectangle in the card's own colour drawn over the part (LV_EVENT_DRAW_POST, or the
// fill's own draw before the line): no layer, no mask, no extra object.
#include "esphome/components/lvgl/lvgl_esphome.h"
#include "../../components/smart_display/ui_scale.h"
#include "../../components/smart_display/theme.h"
#include <algorithm>
#include <cassert>
#include <cmath>
#include <cstdio>
#include <string>
#include <vector>
namespace edge_study {

struct Fonts {const lv_font_t *name,*note,*icon;};
struct Board {const char *name,*look; int width,height,dpi,cols,rows,margin,gx,gy; Fonts f;};

inline lv_obj_t *plain(lv_obj_t *parent,int x,int y,int w,int h) {
  auto *o=lv_obj_create(parent);lv_obj_remove_style_all(o);lv_obj_remove_flag(o,LV_OBJ_FLAG_SCROLLABLE);
  lv_obj_set_pos(o,x,y);lv_obj_set_size(o,w,h);return o;
}
inline lv_obj_t *text(lv_obj_t *p,const char *s,int x,int y,const lv_font_t *f,lv_color_t c) {
  auto *o=lv_label_create(p);lv_obj_remove_style_all(o);lv_label_set_text(o,s);lv_label_set_long_mode(o,LV_LABEL_LONG_MODE_CLIP);
  lv_obj_set_style_text_font(o,f,0);lv_obj_set_style_text_color(o,c,0);lv_obj_set_pos(o,x,y);
  lv_obj_set_size(o,LV_SIZE_CONTENT,lv_font_get_line_height(f));return o;
}
// A band in the card's colour from solid at the edge to clear inwards: the one thing every fade here is.
inline void band(lv_layer_t *layer,lv_area_t a,lv_color_t c,lv_grad_dir_t dir,bool solid_first) {
  lv_draw_rect_dsc_t d;lv_draw_rect_dsc_init(&d);d.bg_opa=LV_OPA_COVER;
  d.bg_grad.dir=dir;d.bg_grad.stops_count=2;
  d.bg_grad.stops[0].color=c;d.bg_grad.stops[0].opa=solid_first?LV_OPA_COVER:LV_OPA_TRANSP;d.bg_grad.stops[0].frac=0;
  d.bg_grad.stops[1].color=c;d.bg_grad.stops[1].opa=solid_first?LV_OPA_TRANSP:LV_OPA_COVER;d.bg_grad.stops[1].frac=255;
  lv_draw_rect(layer,&d,&a);
}
// What a fade needs to know of its part: the card's colour and how wide each band is (0: none at that side).
struct Edges {lv_color_t card;int left=0,right=0,bottom=0;};
inline void fade_post(lv_event_t *e) {
  auto *o=static_cast<lv_obj_t*>(lv_event_get_current_target(e));auto *s=static_cast<Edges*>(lv_event_get_user_data(e));
  lv_area_t a;lv_obj_get_coords(o,&a);auto *layer=lv_event_get_layer(e);
  if(s->left)band(layer,{a.x1,a.y1,a.x1+s->left-1,a.y2},s->card,LV_GRAD_DIR_HOR,true);
  if(s->right)band(layer,{a.x2-s->right+1,a.y1,a.x2,a.y2},s->card,LV_GRAD_DIR_HOR,false);
}

// ---- The graph: 24 samples, Catmull-Rom as the firmware's smooth(), a fill under it ----
struct Graph {std::vector<lv_point_precise_t> pts;int base=0;lv_color_t color,card;lv_opa_t opa;bool fade_down=false;};
inline std::vector<lv_point_precise_t> smooth(const std::vector<lv_point_precise_t> &in) {
  std::vector<lv_point_precise_t> out;const unsigned n=in.size(),steps=4;
  for(unsigned i=0;i+1<n;++i){
    const auto &p0=in[i?i-1:0],&p1=in[i],&p2=in[i+1],&p3=in[i+2<n?i+2:n-1];
    for(unsigned s=0;s<steps;++s){float t=float(s)/steps,t2=t*t,t3=t2*t;
      out.push_back({(lv_value_precise_t)(0.5f*(2*p1.x+(-p0.x+p2.x)*t+(2*p0.x-5*p1.x+4*p2.x-p3.x)*t2+(-p0.x+3*p1.x-3*p2.x+p3.x)*t3)),
                     (lv_value_precise_t)(0.5f*(2*p1.y+(-p0.y+p2.y)*t+(2*p0.y-5*p1.y+4*p2.y-p3.y)*t2+(-p0.y+3*p1.y-3*p2.y+p3.y)*t3))});}
  }
  out.push_back(in.back());return out;
}
// The fill as the firmware draws it (two triangles a step), then, for B and C, one band over the fill alone that
// takes it away towards the bottom: the line is a child and is drawn after, so it stays crisp.
inline void fill_draw(lv_event_t *e) {
  auto *o=static_cast<lv_obj_t*>(lv_event_get_current_target(e));auto *g=static_cast<Graph*>(lv_event_get_user_data(e));
  lv_area_t a;lv_obj_get_coords(o,&a);auto *layer=lv_event_get_layer(e);
  lv_draw_triangle_dsc_t d;lv_draw_triangle_dsc_init(&d);d.color=g->color;d.opa=g->opa;
  const int32_t ox=a.x1,oy=a.y1,base=oy+g->base;int32_t top=INT32_MAX;
  for(size_t i=0;i+1<g->pts.size();++i){const auto &p=g->pts[i],&q=g->pts[i+1];top=std::min<int32_t>({top,(int32_t)p.y,(int32_t)q.y});
    d.p[0]={(lv_value_precise_t)(ox+p.x),(lv_value_precise_t)(oy+p.y)};d.p[1]={(lv_value_precise_t)(ox+q.x),(lv_value_precise_t)(oy+q.y)};d.p[2]={(lv_value_precise_t)(ox+q.x),(lv_value_precise_t)base};lv_draw_triangle(layer,&d);
    d.p[1]=d.p[2];d.p[2]={(lv_value_precise_t)(ox+p.x),(lv_value_precise_t)base};lv_draw_triangle(layer,&d);}
  if(g->fade_down)band(layer,{a.x1,oy+top,a.x2,base},g->card,LV_GRAD_DIR_VER,false);
}
inline const float SAMPLES[24]={0.9f,2.2f,3.1f,2.4f,1.7f,1.6f,1.1f,1.0f,0.45f,0.35f,0.5f,0.38f,0.36f,0.37f,0.36f,0.62f,0.5f,0.44f,0.52f,0.4f,0.42f,0.38f,0.5f,0.54f};

inline void graph(lv_obj_t *card,int x,int y,int w,int h,int top_room,int stroke,lv_color_t color,lv_color_t card_color,int variant,Edges *edges,Graph *g) {
  auto *area=plain(card,x,y,w,h);
  float lo=*std::min_element(SAMPLES,SAMPLES+24),hi=*std::max_element(SAMPLES,SAMPLES+24);
  std::vector<lv_point_precise_t> raw;
  // A and B as today: the curve from stroke/2 to the right end; C reaches past both ends so no end shows.
  const int x0=variant==2?-stroke:stroke/2,x1=variant==2?w+stroke:w-stroke/2-1;
  for(int i=0;i<24;++i){float level=(SAMPLES[i]-lo)/(hi-lo);
    raw.push_back({(lv_value_precise_t)(x0+i*(x1-x0)/23.0f),(lv_value_precise_t)(h-stroke/2-1-level*(h-stroke-1-top_room))});}
  g->pts=smooth(raw);
  if(variant!=2)for(auto &p:g->pts){p.x=std::clamp<int32_t>(p.x,0,w-1);p.y=std::clamp<int32_t>(p.y,0,h-1);}
  g->base=h;g->color=color;g->card=card_color;g->opa=theme::fill_opacity();g->fade_down=variant>0;
  lv_obj_add_event_cb(area,fill_draw,LV_EVENT_DRAW_MAIN,g);
  auto *line=lv_line_create(area);lv_line_set_points(line,g->pts.data(),g->pts.size());
  lv_obj_set_style_line_width(line,stroke,0);lv_obj_set_style_line_color(line,color,0);lv_obj_set_style_line_rounded(line,true,0);
  if(variant==2)lv_obj_add_flag(area,LV_OBJ_FLAG_OVERFLOW_VISIBLE),lv_obj_set_size(line,w,h);
  if(variant>0){edges->card=card_color;lv_obj_add_event_cb(area,fade_post,LV_EVENT_DRAW_POST,edges);}
}

// One wide graph card at `offset` pixels into its roll. Everything the fades need lives as long as the card.
inline const char *NAME="Electricity Meter Power";
struct Card {Edges name_edges,graph_edges;Graph graph;};
inline void card(lv_obj_t *root,const Board &b,int x,int y,int w,int h,int variant,int offset,Card &keep) {
  const bool large=ui::large();
  const lv_color_t card_color=theme::color(theme::CARD),ink=theme::color(theme::INK),muted=theme::color(theme::MUTED);
  const lv_color_t blue=lv_color_hex(theme::ha::BLUE);
  auto *c=plain(root,x,y,w,h);lv_obj_set_style_bg_color(c,card_color,0);lv_obj_set_style_bg_opa(c,LV_OPA_COVER,0);
  lv_obj_set_style_radius(c,ui::px(large?20:14),0);lv_obj_set_style_clip_corner(c,true,0);
  const int pad=ui::px(large?14:10),cw=w-2*pad,ch=h-2*pad;
  const int chart_w=cw*55/100,gap=ui::px(large?10:6),stroke=ui::px(large?3:2);
  const int circle=std::min(ch,ui::px(large?54:40));
  auto *disc=plain(c,pad,pad+(ch-circle)/2,circle,circle);lv_obj_set_style_radius(disc,LV_RADIUS_CIRCLE,0);
  lv_obj_set_style_bg_color(disc,blue,0);lv_obj_set_style_bg_opa(disc,LV_OPA_20,0);
  auto *icon=text(disc,"\U000F140B",0,0,b.f.icon,blue);lv_obj_center(icon);
  const int tx=pad+circle+gap;
  // A and B leave the line as today (to the graph's start); C ends the words a gap before the graph, where it fades in.
  int room=cw-chart_w-gap-circle-gap;
  const int nh=lv_font_get_line_height(b.f.name),vh=lv_font_get_line_height(b.f.note),ty=pad+(ch-nh-vh)/2;
  auto *line=plain(c,tx,ty,room,nh);
  const char *const name=NAME;
  const int spacer=lv_font_get_glyph_width(b.f.name,' ',' ')*LV_LABEL_WAIT_CHAR_COUNT;  // LVGL's own gap between the end and the next start
  lv_point_t size;lv_text_get_size(&size,name,b.f.name,0,0,LV_COORD_MAX,LV_TEXT_FLAG_NONE);
  const int period=size.x+spacer,shift=offset%period;
  text(line,name,-shift,0,b.f.name,ink);text(line,name,period-shift,0,b.f.name,ink);
  if(variant>0){
    keep.name_edges.card=card_color;const int band_w=ui::px(large?24:16);
    // The leading band grows in as the words leave their place and goes again as they come back to it: no letter pops.
    keep.name_edges.left=std::min({shift,period-shift,band_w})*(shift>0);keep.name_edges.right=band_w;
    lv_obj_add_event_cb(line,fade_post,LV_EVENT_DRAW_POST,&keep.name_edges);
  }
  text(c,"1,30 kW",tx,ty+nh,b.f.note,muted);
  if(variant<2){
    keep.graph_edges.left=keep.graph_edges.right=ui::px(large?18:12);
    graph(c,pad+cw-chart_w,pad,chart_w,ch,stroke,stroke,blue,card_color,variant,&keep.graph_edges,&keep.graph);
  }else{
    // To the rim: the graph's box is the card's right part to its outer edge and its bottom edge, its peak a
    // name's height lower than the card's top padding (room to breathe), its left a long fade from under the words.
    const int gx=pad+cw-chart_w-gap,gw=w-gx,gy=pad,gh=h-gy;
    keep.graph_edges.left=ui::px(large?18:12);keep.graph_edges.right=0;
    graph(c,gx,gy,gw,gh,ui::px(large?10:6),stroke,blue,card_color,variant,&keep.graph_edges,&keep.graph);
  }
}

inline void save(lv_obj_t *root,const std::string &path) {
  lv_obj_update_layout(root);auto *buf=lv_snapshot_take(root,LV_COLOR_FORMAT_RGB888);assert(buf);
  FILE *fp=fopen(path.c_str(),"wb");assert(fp);fprintf(fp,"P6\n%d %d\n255\n",int(buf->header.w),int(buf->header.h));
  for(int y=0;y<int(buf->header.h);++y)for(int x=0;x<int(buf->header.w);++x){const auto *p=buf->data+y*buf->header.stride+3*x;uint8_t rgb[]={p[2],p[1],p[0]};fwrite(rgb,1,3,fp);}
  fclose(fp);lv_draw_buf_destroy(buf);printf("SAVED %s\n",path.c_str());
}
// The card twice as wide as a cell and one cell high, on the page's ground with a margin around it; at rest and rolling.
inline void render(const Board &b,const std::string &out,bool dark) {
  ui::configure(b.dpi,b.look);theme::set_dark(dark);
  const int cw=(b.width-2*b.margin-(b.cols-1)*b.gx)/b.cols,ch=(b.height-2*b.margin-(b.rows-1)*b.gy)/b.rows;
  const int w=2*cw+b.gx,h=ch,m=b.margin;
  for(int variant=0;variant<3;++variant)for(int frame=0;frame<2;++frame){
    Card keep;
    auto *root=plain(lv_screen_active(),0,0,w+2*m,h+2*m);
    lv_obj_set_style_bg_color(root,theme::color(theme::PAGE),0);lv_obj_set_style_bg_opa(root,LV_OPA_COVER,0);
    card(root,b,m,m,w,h,variant,frame?ui::px(ui::large()?70:50):0,keep);
    save(root,out+"/"+b.name+"-"+"ABC"[variant]+(frame?"-roll":"-rest")+(dark?"-dark":"")+".ppm");
    lv_obj_delete(root);
  }
}
// A whole round as the glass shows it, rest to rest, 30 frames a second: marquee()'s reading pause (1400 ms), one
// round at lv_anim_speed(ui::px(24)) eased in and out (marquee_ease), then the repeat delay (1800 ms). A over B.
inline void render_video(const Board &b,const std::string &out,bool dark) {
  ui::configure(b.dpi,b.look);theme::set_dark(dark);
  const int cw=(b.width-2*b.margin-(b.cols-1)*b.gx)/b.cols,ch=(b.height-2*b.margin-(b.rows-1)*b.gy)/b.rows;
  const int w=2*cw+b.gx,h=ch,m=b.margin;
  lv_point_t size;lv_text_get_size(&size,NAME,b.f.name,0,0,LV_COORD_MAX,LV_TEXT_FLAG_NONE);
  const int distance=size.x+lv_font_get_glyph_width(b.f.name,' ',' ')*LV_LABEL_WAIT_CHAR_COUNT;
  const uint32_t roll=uint32_t(distance)*1000u/uint32_t(ui::px(24)),pause=1400,after=1800,total=pause+roll+after;
  const int note_h=lv_font_get_line_height(b.f.note);
  int frame=0;
  for(uint32_t t=0;t<=total;t+=33,++frame){
    lv_anim_t a;lv_anim_init(&a);a.start_value=0;a.end_value=distance;a.duration=roll;
    a.act_time=(int32_t)std::clamp<int64_t>((int64_t)t-pause,0,roll);
    const int offset=a.act_time>=(int32_t)roll?distance:lv_anim_path_ease_in_out(&a);
    auto *root=plain(lv_screen_active(),0,0,w+2*m,2*(h+note_h+m)+m);
    lv_obj_set_style_bg_color(root,theme::color(theme::PAGE),0);lv_obj_set_style_bg_opa(root,LV_OPA_COVER,0);
    Card ka,kb;
    for(int v=0;v<2;++v){
      const int y=m+v*(h+note_h+m);
      text(root,v?"B  soft edges":"A  today",m,y,b.f.note,theme::color(theme::MUTED));
      card(root,b,m,y+note_h,w,h,v,offset,v?kb:ka);
    }
    char name[256];snprintf(name,sizeof name,"%s/video-%s%s/%04d.ppm",out.c_str(),b.name,dark?"-dark":"",frame);
    save(root,name);lv_obj_delete(root);
  }
}
}  // namespace edge_study
