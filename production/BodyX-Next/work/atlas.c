#include <math.h>
void atlas(int size,int count,const int *idx,const float *uv,const float *pos,float *out){
 for(int tri=0;tri<count;tri++){
 int a=idx[3*tri],b=idx[3*tri+1],c=idx[3*tri+2];float x[3],y[3];int ids[3]={a,b,c};for(int j=0;j<3;j++){x[j]=uv[2*ids[j]]*size-.5f;y[j]=(1-uv[2*ids[j]+1])*size-.5f;}
 float den=(y[1]-y[2])*(x[0]-x[2])+(x[2]-x[1])*(y[0]-y[2]);if(fabsf(den)<1e-7f)continue;
 for(int v=fmaxf(0,ceilf(fminf(y[0],fminf(y[1],y[2]))));v<=fminf(size-1,fmaxf(y[0],fmaxf(y[1],y[2])));v++)
 for(int u=fmaxf(0,ceilf(fminf(x[0],fminf(x[1],x[2]))));u<=fminf(size-1,fmaxf(x[0],fmaxf(x[1],x[2])));u++){
 float f=((y[1]-y[2])*(u-x[2])+(x[2]-x[1])*(v-y[2]))/den,g=((y[2]-y[0])*(u-x[2])+(x[0]-x[2])*(v-y[2]))/den,h=1-f-g;if(f<0||g<0||h<0)continue;
 for(int k=0;k<3;k++)out[3*(v*size+u)+k]=f*pos[3*a+k]+g*pos[3*b+k]+h*pos[3*c+k];}}
}
