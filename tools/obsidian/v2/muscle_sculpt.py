"""Attachment-guided relief on the registered BodyX skin, in Y-up metres."""
from pathlib import Path
import argparse
import json
import struct
import sys

import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.spatial import cKDTree
from scipy.ndimage import gaussian_filter, map_coordinates

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools/anatomy-pipeline"))
import bxm_py as bx
from retopology import adjacency
from surface import pack_surface


def smooth(x):
    x = np.clip(x, 0, 1)
    return x*x*(3-2*x)


def sculpt(p, f, adj, degree, upper_body=False):
    # Use the broad tissue normal, so the normal of a sliver or a cut edge cannot
    # emboss a crease into the tissue. All layers share the same welded vertices.
    normal = bx.vertex_normals(p, f)
    for _ in range(8):
        normal = .55*normal + .45*(adj @ normal)/degree[:, None]
    normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-9)
    x, y, z = p.T
    lateral = np.abs(x)
    side = np.sign(x)
    chart = np.column_stack((lateral, y))
    layers = {}

    def stroke(name, direction, amplitude, points):
        # Each knot is (distance from midline, height, half-width). Bellies rise
        # and taper along the arc. The cross section has a rounded central plane.
        pts = np.array(points)
        arc = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pts[:, :2], axis=0), axis=1))]
        t = np.linspace(0, arc[-1], max(30, int(arc[-1]/.001)))
        trace = PchipInterpolator(arc, pts, axis=0)(t)
        index = cKDTree(trace[:, :2]).query(chart)[1]
        across = np.linalg.norm(chart-trace[index, :2], axis=1)/trace[index, 2]
        ends = smooth(t[index]/(.22*arc[-1]))*smooth((arc[-1]-t[index])/(.21*arc[-1]))
        nx, nz = direction
        orient = normal[:, 0]*side*nx + normal[:, 2]*nz
        # The arm lies close to the side of the rib cage in this standing pose.
        # Choose the chart's outward-facing sheet and fade round its silhouette.
        facing = smooth((orient+.10)/.89)
        value = amplitude*np.exp(-1.85*across**2)*ends*facing
        layers[name] = layers.get(name, 0) + value

    front, back, outer = (0,1), (0,-1), (1,0)
    # Widths describe the apparent soft-tissue planes, not individual fascicles.
    stroke('Pectoralis major',front,.017,[(.005,1.258,.030),(.045,1.278,.051),(.094,1.298,.066),(.145,1.309,.040),(.191,1.357,.017)])
    stroke('Pectoralis major',front,.010,[(.010,1.356,.022),(.052,1.357,.031),(.104,1.351,.035),(.151,1.344,.028),(.193,1.361,.014)])
    stroke('Anterior axillary fold',(.42,.91),.006,[(.049,1.241,.017),(.104,1.245,.025),(.149,1.271,.018),(.181,1.316,.014),(.193,1.355,.009)])
    stroke('Deltoid',(.53,.85),.012,[(.124,1.424,.025),(.173,1.402,.033),(.207,1.365,.033),(.224,1.318,.026),(.228,1.255,.010)])
    stroke('Deltoid',outer,.010,[(.178,1.430,.028),(.215,1.410,.036),(.248,1.376,.032),(.253,1.333,.029),(.234,1.259,.014)])
    stroke('Deltoid',(.48,-.88),.013,[(.115,1.410,.020),(.159,1.398,.037),(.201,1.370,.039),(.222,1.318,.028),(.228,1.255,.012)])
    stroke('Biceps and brachialis',front,.014,[(.198,1.339,.022),(.203,1.282,.032),(.213,1.211,.038),(.223,1.160,.028),(.225,1.082,.011)])
    stroke('Biceps and brachialis',(.91,.41),.007,[(.229,1.267,.015),(.245,1.211,.020),(.249,1.151,.018),(.233,1.094,.008)])
    stroke('Triceps',back,.013,[(.182,1.344,.025),(.189,1.292,.031),(.207,1.244,.035),(.210,1.180,.026),(.226,1.108,.012)])
    stroke('Triceps',(.69,-.72),.010,[(.223,1.345,.024),(.239,1.285,.026),(.249,1.231,.024),(.239,1.184,.019),(.224,1.150,.009)])
    stroke('Forearm',(.77,.64),.008,[(.247,1.166,.012),(.254,1.103,.024),(.270,1.039,.023),(.273,.970,.018),(.265,.867,.008)])
    stroke('Forearm',(-.35,.94),.006,[(.212,1.107,.011),(.224,1.056,.025),(.241,.995,.020),(.251,.930,.014),(.257,.851,.006)])
    for height, width, rise in [(1.193,.031,.008),(1.126,.033,.008),(1.059,.032,.007),(.985,.039,.004)]:
        stroke('Rectus abdominis',front,rise,[(.006,height+.003,width*.8),(.033,height,width),(.055,height-.003,width*.96),(.077,height+.012,width*.55)])
    for height, rise in [(1.26,.0070),(1.216,.0075),(1.173,.0055)]:
        stroke('Serratus and obliques',(.75,.66),rise,[(.153,height+.030,.012),(.146,height+.003,.016),(.128,height-.018,.016),(.104,height-.038,.010)])
    stroke('Serratus and obliques',(.67,.74),.007,[(.132,1.170,.029),(.115,1.104,.039),(.103,1.042,.040),(.074,.977,.026),(.038,.936,.012)])
    stroke('Latissimus and teres',(.51,-.86),.016,[(.047,1.006,.038),(.088,1.092,.047),(.117,1.177,.049),(.147,1.244,.039),(.171,1.308,.022)])
    stroke('Latissimus and teres',back,.011,[(.073,1.273,.021),(.111,1.291,.034),(.142,1.308,.027),(.178,1.325,.014)])
    stroke('Scapula and trapezius',back,.008,[(.020,1.413,.023),(.065,1.390,.034),(.110,1.369,.048),(.151,1.365,.028),(.175,1.375,.012)])
    stroke('Scapula and trapezius',back,.008,[(.009,1.136,.014),(.030,1.222,.024),(.060,1.305,.034),(.102,1.366,.029),(.149,1.394,.015)])
    stroke('Spinal erectors',back,.007,[(.025,.908,.018),(.041,1.006,.022),(.041,1.105,.024),(.037,1.203,.021),(.031,1.289,.015)])
    stroke('Gluteal fan',back,.014,[(.019,.945,.026),(.050,.898,.050),(.090,.844,.051),(.124,.799,.041),(.139,.746,.020)])
    stroke('Gluteal fan',(.81,-.58),.008,[(.085,.984,.021),(.114,.937,.037),(.139,.875,.040),(.146,.817,.022)])
    stroke('Rectus femoris',front,.015,[(.126,.894,.018),(.119,.814,.030),(.103,.710,.035),(.097,.614,.029),(.086,.471,.014)])
    stroke('Vastus lateralis',(.77,.64),.015,[(.137,.825,.026),(.153,.750,.043),(.153,.638,.039),(.137,.557,.031),(.106,.470,.012)])
    stroke('Vastus medialis',(-.44,.90),.014,[(.084,.739,.020),(.078,.640,.028),(.062,.559,.036),(.057,.507,.029),(.077,.454,.012)])
    stroke('Hamstrings',back,.014,[(.067,.813,.027),(.086,.748,.039),(.107,.654,.034),(.121,.559,.027),(.113,.442,.014)])
    stroke('Hamstrings',back,.011,[(.085,.815,.022),(.058,.736,.034),(.047,.640,.029),(.040,.540,.021),(.053,.432,.009)])
    stroke('Gastrocnemius',back,.013,[(.066,.447,.016),(.066,.385,.029),(.053,.321,.031),(.062,.263,.024),(.080,.198,.012)])
    stroke('Gastrocnemius',(.41,-.91),.011,[(.105,.442,.016),(.117,.391,.024),(.123,.345,.027),(.112,.292,.020),(.088,.240,.009)])
    stroke('Soleus and tibialis',(.92,-.39),.006,[(.124,.369,.017),(.129,.295,.021),(.111,.217,.016),(.092,.132,.009),(.089,.092,.006)])
    stroke('Soleus and tibialis',(.42,.91),.005,[(.108,.403,.013),(.115,.339,.020),(.106,.261,.016),(.094,.181,.010),(.090,.101,.006)])
    if upper_body:
        # Rebalance the existing relief. Keep the V2 envelope as the tissue floor.
        for key, scale in {
            'Pectoralis major': .23, 'Anterior axillary fold': .45, 'Deltoid': .48,
            'Biceps and brachialis': .62, 'Triceps': .58, 'Rectus abdominis': .76,
            'Latissimus and teres': .40, 'Scapula and trapezius': .48,
        }.items():
            layers[key] *= scale

        def plane(name, cx, cy, width, height, angle, facing, rise, region):
            # Elliptic planes with independent cross-sections and oblique principal axes.
            a = np.radians(angle)
            dx, dy = lateral-cx, y-cy
            u = (dx*np.cos(a)+dy*np.sin(a))/width
            v = (-dx*np.sin(a)+dy*np.cos(a))/height
            radial = np.sqrt(u*u+v*v)
            falloff = 1-smooth(radial)
            nx,nz = facing
            dot = normal[:,0]*side*nx+normal[:,2]*nz
            layers[name] = layers.get(name,0)+rise*falloff*smooth((dot+.16)/.98)*region

        torso = smooth((.194-lateral)/.036)
        arm = smooth((lateral-.153)/.040)
        sternum = smooth((lateral-.002)/.032)
        plane('Clavicular shelf',.102,1.364,.132,.062,-10,(.12,.99),.017,torso*sternum)
        plane('Sternocostal fan',.095,1.294,.119,.071,18,(.10,.99),.015,torso*sternum)
        plane('Anterior axillary fold',.151,1.303,.067,.027,49,(.57,.82),.009,torso)
        plane('Deltoid anterior',.208,1.361,.080,.042,-58,(.48,.88),.016,arm)
        plane('Deltoid posterior',.209,1.362,.088,.049,-52,(.51,-.86),.019,arm)
        plane('Anterior upper arm',.214,1.217,.104,.041,-83,(.13,.99),.017,arm)
        plane('Triceps long head',.201,1.235,.116,.036,-77,(-.15,-.99),.016,arm)
        plane('Triceps lateral head',.238,1.257,.088,.034,-82,(.81,-.59),.015,arm)
        plane('Lat lateral sweep',.124,1.189,.158,.061,69,(.91,-.42),.023,torso)
        plane('Lat posterior fold',.115,1.247,.102,.060,41,(.51,-.86),.015,torso)
        plane('Lower trapezius',.057,1.303,.114,.047,56,(.09,-1),.009,torso)
        plane('Infraspinatus plane',.116,1.362,.092,.051,9,(.12,-.99),.012,torso)
    values = np.array(list(layers.values())).T
    for _ in range(5):
        values = .52*values + .48*(adj @ values)/degree[:, None]
    # Smoothly limit superposed bellies where two muscle layers meet.
    total = values.sum(axis=1)
    factor = .023*np.tanh(total/.023)/np.maximum(total, 1e-12)
    return list(layers), (values*factor[:,None]).T.astype('f'), normal.astype('f')


def fascia_field(p, f, values, normal):
    # Average vector displacement through a narrow tissue band in world space.
    # Voxel mass weighting makes the result independent of semantic cut density.
    spacing=.006
    origin=p.min(0)-.030
    xyz=((p-origin)/spacing).T
    ij=np.rint(xyz).astype(int)
    shape=tuple(ij.max(1)+6)
    voxel=np.ravel_multi_index(ij,shape)
    cross=np.cross(p[f[:,1]]-p[f[:,0]],p[f[:,2]]-p[f[:,0]])
    mass=np.bincount(f.ravel(),weights=np.repeat(np.linalg.norm(cross,axis=1),3),minlength=len(p))
    def sample(data):
        volume=np.bincount(voxel,weights=data,minlength=np.prod(shape)).reshape(shape)
        blurred=gaussian_filter(volume,1.38,truncate=3)
        return map_coordinates(blurred,xyz,order=1)
    den=np.maximum(sample(mass),1e-14)
    out=[]
    for v in values:
        out.append(np.stack([sample(v*mass*axis)/den for axis in normal.T],axis=1))
    return np.asarray(out,dtype='f')


def protect_triangles(p,f,layers):
    # Preserve orientation across very narrow triangles at cutaway interfaces.
    delta=layers.sum(axis=0,dtype='d')
    q=p+delta
    a,b,c=p[f].transpose(1,0,2)
    n=np.cross(b-a,c-a)
    area=np.linalg.norm(n,axis=1)
    n=n/np.maximum(area[:,None],1e-18)
    for step in range(150):
        a,b,c=q[f].transpose(1,0,2)
        signed=(np.cross(b-a,c-a)*n).sum(1)
        bad=np.flatnonzero(signed<.035*area)
        if not len(bad):break
        for i in bad:
            ids=f[i]; a,b,c=q[ids];s=np.dot(np.cross(b-a,c-a),n[i])
            if s>=.04*area[i]:continue
            gb=np.cross(c-a,n[i]); gc=np.cross(n[i],b-a)
            g=np.stack((-gb-gc,gb,gc))
            q[ids]+=(.065*area[i]-s)*g/max(np.square(g).sum(),1e-20)
    if len(bad):raise ValueError(f'{len(bad)} unresolved cutaway triangles')
    change=q-p-delta
    strength=np.linalg.norm(layers,axis=2)
    weights=strength/np.maximum(strength.sum(0),1e-20)
    layers+=weights[:,:,None]*change
    print('registration correction mm',1000*np.linalg.norm(change,axis=1).max(),flush=True)
    return layers


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--upper-body', action='store_true')
    upper = parser.parse_args().upper_body
    stage = ROOT/'out'/('upper-body' if upper else 'muscle-study')
    stage.mkdir(parents=True, exist_ok=True)
    base = ROOT/'out/obsidian-v2'
    src = ROOT/'Assets/Fallback/Obsidian-V1'
    cage = np.load(base/'fresh-surface.npz')
    p, f, owner, uv = (cage[k] for k in ('p','f','owner','uv'))
    adj, deg = adjacency(p,f)
    names, values, normal = sculpt(p,f,adj,deg,upper)
    layers = protect_triangles(p, f, fascia_field(p,f,values,normal))
    final = p+layers.sum(axis=0,dtype="d")
    np.savez_compressed(stage/'fresh-surface.npz', p=final, f=f, owner=owner, uv=uv,
                        rest=p, offsets=layers, layer_names=names)
    raw = (src/'body_obsidian.bxm').read_bytes()
    offset = 8+struct.unpack_from('<I', raw, 4)[0]
    h, meshes = bx.read(src/'body_obsidian.bxm')
    h['obsidian']['study'] = 'upper-body' if upper else 'muscle-sculpt'
    catalog = json.loads((src/'catalog_obsidian.json').read_text())
    parts = {s['id']:s for s in catalog['structures']}
    skin = [k for k in meshes if k.startswith('skin_')]
    pack_surface(stage,h,meshes,catalog,parts,raw[offset:],skin,final,f,owner,uv,adj,deg,cast_folder=base)
    print('Editable muscle layers', len(names), 'maximum displacement in mm', 1000*np.linalg.norm(final-p,axis=1).max())


if __name__ == '__main__':
    main()
