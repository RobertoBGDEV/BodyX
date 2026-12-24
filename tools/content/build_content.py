"""
Source of truth for BodyX training content -> Content/content.json

Run:  python3 tools/content/build_content.py [path/to/catalog.json]
With a catalog, every target's anatomical base names are validated against the sculpture.

Research (tools/content/research/: one file per exercise, every paper checked on Europe PMC) is attached to
its exercise: range of motion, phases, each muscle's level per phase (measured where a study gives it,
otherwise biomechanics), whole-rep values with their units and sources, the sticking point, takeaways,
variations and the gaps in the evidence. Where the research names a muscle, its role (primary, secondary,
stabiliser) replaces the hand-written one. A lab's activation curves are drawn from those phase levels: they
show the relative shape across the rep, not one trial's measurements. Labs carry no share-of-work bars, since
no study measured force shares for these lifts.
"""
import glob, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
P, S, X = 'primary', 'secondary', 'stabilizer'

# ------------------------------------------------------------------ targets
T = lambda id, name, anat, group, bases, note=None: dict(id=id, name=name, anatomical=anat, group=group, bases=bases, note=note)
TARGETS = [
    T('pec_upper', 'Upper chest', 'Clavicular head of pectoralis major', 'chest', ['Clavicular head of pectoralis major muscle']),
    T('pec_mid', 'Mid & lower chest', 'Sternocostal head of pectoralis major', 'chest',
      ['Sternocostal head of pectoralis major muscle', '(Abdominal part of pectoralis major muscle)']),
    T('pec_minor', 'Pec minor', 'Pectoralis minor · subclavius', 'chest', ['Pectoralis minor muscle', 'Subclavius muscle'],
      'Both lie under pectoralis major. The subclavius steadies the collarbone in the same movements; no study has '
      'measured it during training.'),
    T('delt_front', 'Front delt', 'Clavicular (anterior) part of deltoid', 'shoulders', ['Clavicular part of deltoid muscle']),
    T('delt_side', 'Side delt', 'Acromial (lateral) part of deltoid', 'shoulders', ['Acromial part of deltoid muscle']),
    T('delt_rear', 'Rear delt', 'Spinal (posterior) part of deltoid', 'shoulders', ['Scapular spinal part of deltoid muscle']),
    T('rotator_cuff', 'Rotator cuff', 'Supraspinatus · infraspinatus · teres minor · subscapularis', 'rotator_cuff',
      ['Supraspinatus muscle', 'Infraspinatus muscle', 'Teres minor muscle', 'Subscapularis muscle']),
    T('traps_upper', 'Upper traps', 'Descending trapezius · levator scapulae', 'traps', ['Descending part of trapezius muscle', 'Levator scapulae']),
    T('traps_mid', 'Mid traps', 'Transverse trapezius', 'traps', ['Transverse part of trapezius muscle']),
    T('traps_lower', 'Lower traps', 'Ascending trapezius', 'traps', ['Ascending part of trapezius muscle']),
    T('lats', 'Lats', 'Latissimus dorsi', 'lats', ['Latissimus dorsi muscle']),
    T('teres_major', 'Teres major', 'Teres major', 'upper_back', ['Teres major muscle']),
    T('rhomboids', 'Rhomboids', 'Rhomboid major · minor', 'upper_back', ['Rhomboid major muscle', 'Rhomboid minor muscle']),
    T('serratus', 'Serratus anterior', 'Serratus anterior', 'serratus', ['Serratus anterior muscle']),
    T('biceps', 'Biceps', 'Biceps brachii (long & short heads)', 'biceps', ['Long head of biceps brachii', 'Short head of biceps brachii']),
    T('brachialis', 'Brachialis', 'Brachialis · coracobrachialis', 'biceps', ['Brachialis muscle', 'Coracobrachialis muscle']),
    T('brachioradialis', 'Brachioradialis', 'Brachioradialis', 'forearms', ['Brachioradialis muscle']),
    T('forearm_flexors', 'Forearm flexors', 'Wrist & finger flexors', 'forearms',
      ['Flexor carpi radialis', 'Palmaris longus muscle', 'Humeral head of flexor carpi ulnaris', 'Ulnar head of flexor carpi ulnaris',
       'Humero-ulnar head of flexor digitorum superficialis', 'Radial head of flexor digitorum superficialis', 'Flexor digitorum profundus',
       'Flexor pollicis longus']),
    T('forearm_extensors', 'Forearm extensors', 'Wrist & finger extensors', 'forearms',
      ['Extensor carpi radialis longus', 'Extensor carpi radialis brevis', 'Extensor digitorum', 'Extensor digiti minimi',
       'Humeral head of extensor carpi ulnaris', 'Ulnar head of extensor carpi ulnaris', 'Extensor indicis'],
      'They hold the wrist up in every hard grip, so gripping trains them too.'),
    T('triceps_long', 'Triceps long head', 'Long head of triceps brachii', 'triceps', ['Long head of triceps brachii'],
      'Crosses the shoulder too, so overhead work trains it at long length.'),
    T('triceps_short', 'Triceps lateral & medial', 'Lateral and medial heads of triceps · anconeus', 'triceps',
      ['Lateral head of triceps brachii', 'Medial head of triceps brachii', 'Anconeus muscle']),
    T('rectus_abdominis', 'Abs', 'Rectus abdominis · pyramidalis', 'abs', ['Rectus abdominis muscle', 'Pyramidalis muscle']),
    T('obliques', 'Obliques', 'External & internal abdominal obliques', 'obliques', ['External abdominal oblique muscle', 'Internal abdominal oblique muscle']),
    T('transversus', 'Transversus abdominis', 'Transversus abdominis', 'deep_core', ['Transversus abdominis muscle']),
    T('quadratus_lumborum', 'Quadratus lumborum', 'Quadratus lumborum', 'deep_core', ['Quadratus lumborum muscle']),
    T('erectors', 'Spinal erectors', 'Iliocostalis · longissimus · spinalis', 'lower_back',
      ['Iliocostalis lumborum muscle', 'Iliocostalis thoracis muscle', 'Longissimus thoracis muscle', 'Spinalis thoracis muscle'],
      'Their neck parts (the colli and capitis parts) extend the head and neck, so they train with the neck extensors.'),
    T('multifidus', 'Multifidus', 'Multifidus', 'lower_back', ['Multifidus lumborum muscle', 'Multifidus thoracis muscle', 'Multifidus colli muscle']),
    T('glute_max', 'Glute max', 'Gluteus maximus', 'glutes', ['Gluteus maximus muscle']),
    T('glute_med', 'Glute med & min', 'Gluteus medius · minimus', 'glutes', ['Gluteus medius muscle', 'Gluteus minimus muscle'],
      'They hold the pelvis level every time you stand on one leg.'),
    T('tfl', 'TFL & IT band', 'Tensor fasciae latae · iliotibial tract', 'glutes', ['Tensor fasciae latae', 'Iliotibial tract'],
      'Flexes, abducts and turns the hip inward, and tightens the IT band down the outer thigh.'),
    T('deep_rotators', 'Deep hip rotators', 'Piriformis · gemelli · obturators · quadratus femoris', 'deep_hip',
      ['Piriformis muscle', 'Superior gemellus muscle', 'Inferior gemellus muscle', 'Obturator internus', 'Obturator externus', 'Quadratus femoris muscle']),
    T('hip_flexors', 'Hip flexors', 'Iliacus · psoas major', 'hip_flexors', ['Iliacus muscle', 'Psoas major'],
      'Psoas lies deep behind the abdomen; only the iliacus reaches the surface, in the groin.'),
    T('rectus_femoris', 'Rectus femoris', 'Rectus femoris', 'quads', ['Rectus femoris muscle'], 'The only quad that also crosses the hip.'),
    T('vasti', 'Vasti', 'Vastus lateralis · medialis · intermedius', 'quads', ['Vastus lateralis muscle', 'Vastus medialis muscle', 'Vastus intermedius muscle']),
    T('sartorius', 'Sartorius', 'Sartorius', 'quads', ['Sartorius muscle'],
      'The longest muscle in the body: flexes, abducts and turns out the hip, and helps bend the knee.'),
    T('hamstrings', 'Hamstrings', 'Biceps femoris · semitendinosus · semimembranosus', 'hamstrings',
      ['Long head of biceps femoris', 'Short head of biceps femoris', 'Semitendinosus muscle', 'Semimembranosus muscle']),
    T('adductors', 'Adductors', 'Adductor magnus · longus · brevis · gracilis · pectineus', 'adductors',
      ['Adductor magnus', 'Adductor longus', 'Adductor brevis', '(Adductor minimus)', 'Gracilis muscle', 'Pectineus muscle']),
    T('gastrocnemius', 'Gastrocnemius', 'Medial & lateral heads of gastrocnemius · plantaris', 'calves',
      ['Medial head of gastrocnemius', 'Lateral head of gastrocnemius', 'Plantaris muscle'], 'Crosses the knee, so it works best with the knee straight.'),
    T('soleus', 'Soleus', 'Soleus', 'calves', ['Soleus muscle'], 'Works hardest when the knee is bent.'),
    T('deep_calf', 'Deep calf', 'Tibialis posterior · long toe flexors', 'calves',
      ['Tibialis posterior muscle', 'Flexor digitorum longus', 'Flexor hallucis longus'], 'Hold up the arch and press the toes into the ground.'),
    T('popliteus', 'Popliteus', 'Popliteus', 'calves', ['Popliteus muscle'], 'Unlocks the straight knee so it can start to bend.'),
    T('tibialis_anterior', 'Tibialis anterior', 'Tibialis anterior · long toe extensors', 'shins',
      ['Tibialis anterior muscle', 'Extensor digitorum longus', 'Extensor hallucis longus']),
    T('fibularis', 'Fibularis', 'Fibularis longus · brevis · tertius', 'shins', ['Fibularis longus muscle', 'Fibularis brevis muscle', 'Fibularis tertius muscle'],
      'Turn the sole outward and guard the ankle against rolling.'),
    T('foot_intrinsics', 'Foot intrinsics', 'Short muscles of the sole and the top of the foot', 'feet',
      ['Abductor hallucis', 'Flexor digitorum brevis', 'Abductor digiti minimi of foot', 'Quadratus plantae muscle', 'Lumbrical muscles of foot',
       'Medial head of flexor hallucis brevis', 'Lateral head of flexor hallucis brevis', 'Oblique head of adductor hallucis',
       'Transverse head of adductor hallucis', 'Flexor digiti minimi of foot', '(Opponens digiti minimi muscle of foot)',
       'Plantar interossei muscles', 'Dorsal interossei muscles of foot', 'Extensor digitorum brevis', 'Extensor hallucis brevis'],
      'They shape and stiffen the arch and keep the toes long and spread.'),
    T('pelvic_floor', 'Pelvic floor', 'Levator ani · coccygeus · external anal sphincter', 'pelvic_floor',
      ['Pubococcygeus muscle', 'Pubo-analis muscle', 'Iliococcygeus muscle', 'Coccygeus muscle', 'External anal sphincter'],
      'A muscular sling across the bottom of the pelvis that supports the organs and controls continence.'),
    T('neck_flexors', 'Neck flexors', 'Sternocleidomastoid · scalenes', 'neck',
      ['Sternocleidomastoid muscle', 'Scalenus anterior muscle', 'Scalenus medius muscle', 'Scalenus posterior muscle']),
    T('neck_extensors', 'Neck extensors', 'Splenius · semispinalis colli · neck erectors · suboccipitals', 'neck',
      ['Splenius capitis muscle', 'Splenius colli muscle', 'Semispinalis colli muscle', 'Iliocostalis colli muscle',
       'Longissimus colli muscle', 'Longissimus capitis muscle', 'Spinalis colli muscle', 'Spinalis capitis muscle',
       'Rectus posterior major capitis muscle', 'Rectus posterior minor capitis muscle', 'Obliquus inferior capitis muscle',
       'Obliquus superior capitis muscle'],
      'The neck parts of the erector spinae run from the upper back to the neck and skull. The small suboccipital muscles '
      'under the skull fine-tune the head\'s position; surface EMG cannot reach them.'),
    T('deep_neck_flexors', 'Deep neck flexors', 'Longus colli · longus capitis · rectus capitis anterior & lateralis', 'neck',
      ['Longus colli muscle', 'Longus capitis muscle', 'Rectus anterior capitis muscle', 'Rectus lateralis capitis muscle'],
      'They hold the neck\'s curve from the front, on the spine behind the throat. A slow chin nod trains them.'),
    T('hyoid', 'Throat (hyoid) muscles', 'Digastric · mylohyoid · stylohyoid · geniohyoid · omohyoid · sternohyoid · '
      'sternothyroid · thyrohyoid', 'neck',
      ['Anterior belly of digastric muscle', 'Posterior belly of digastric muscle', 'Mylohyoid muscle', 'Stylohyoid muscle',
       'Geniohyoid muscle', 'Omohyoid muscle', 'Sternohyoid muscle', 'Sternothyroid muscle', 'Thyrohyoid muscle'],
      'They lift and lower the hyoid bone and the larynx for swallowing and speech; a resisted chin tuck trains the '
      'muscles above the hyoid.'),
    T('deep_spine', 'Deep spine muscles', 'Rotatores · interspinales · intertransversarii · semispinalis thoracis', 'lower_back',
      ['Rotatores', 'Interspinales colli muscles', 'Interspinales thoracis muscles', 'Interspinales lumborum muscles',
       'Dorsal parts of lateral intertransversarii lumborum muscles', 'Ventral parts of lateral intertransversarii lumborum muscles',
       'Semispinalis thoracis muscle'],
      'Short muscles between neighbouring vertebrae that steady and sense each segment. Surface EMG cannot record them; '
      'they work with the multifidus whenever the spine extends or holds still.'),
    T('diaphragm', 'Diaphragm & breathing-in muscles', 'Diaphragm · external intercostals · levatores costarum · '
      'serratus posterior superior', 'breathing',
      ['Diaphragm', 'External intercostal muscles', 'Levatores longi costarum', 'Levatores breves costarum',
       'Serratus posterior superior muscle'],
      'The diaphragm draws air in. With the abdominal wall it also raises the pressure inside the abdomen that braces the '
      'spine under a heavy load. The serratus posterior superior may mostly sense posture rather than lift the ribs.'),
    T('breathing_out', 'Breathing-out muscles', 'Internal & innermost intercostals · transversus thoracis · '
      'serratus posterior inferior', 'breathing',
      ['Internal intercostal muscles', 'Innermost intercostal muscles', 'Transversus thoracis muscle',
       'Serratus posterior inferior muscle'],
      'Breathing out at rest is passive. These muscles, with the abdominal wall, work when you breathe out hard.'),
    # arms and hands (appended: target order indexes baked region maps)
    T('forearm_rotators', 'Forearm rotators', 'Pronator teres · pronator quadratus · supinator', 'forearms',
      ['Superficial head of pronator teres', 'Deep head of pronator teres', 'Pronator quadratus', 'Supinator'],
      'The pronators turn the palm down, pronator quadratus in every turn and pronator teres against load; the supinator '
      'turns it up, with the biceps against resistance.'),
    T('thumb_extensors', 'Thumb extensors', 'Abductor pollicis longus · extensor pollicis brevis & longus', 'forearms',
      ['Abductor pollicis longus', 'Extensor pollicis brevis', 'Extensor pollicis longus'],
      'They cross the lower forearm over the wrist extensors to open the thumb.'),
    T('thenar', 'Thumb pad', 'Thenar muscles · adductor pollicis', 'hands',
      ['Abductor pollicis brevis', 'Superficial head of flexor pollicis brevis', 'Deep head of flexor pollicis brevis',
       'Opponens pollicis muscle', 'Oblique head of adductor pollicis', 'Transverse head of adductor pollicis'],
      'The ball of the thumb and the thumb web: they oppose, flex and clamp the thumb in every pinch.'),
    T('hand_intrinsics', 'Hand muscles', 'Interossei · lumbricals · little-finger muscles', 'hands',
      ['Dorsal interossei muscles of hand', 'Palmar interossei muscles', 'Lumbrical muscles of hand',
       'Abductor digiti minimi of hand', 'Flexor digiti minimi of hand', 'Opponens digiti minimi muscle of hand'],
      'Spread and close the fingers, bend the knuckles with the fingers straight and cup the palm.'),
]

# Everyday names and notes: BodyX is for everyone, not only gym regulars. The name is what the app shows; the
# gym name above stays as `aka` (search still finds "front delt"), and `anatomical` stays as the subtitle.
PLAIN_TARGETS = {
    'pec_upper': ('Upper chest', None),
    'pec_mid': ('Middle & lower chest', None),
    'pec_minor': ('Small chest muscles', 'Two small muscles under the main chest muscle. They pull the shoulder blade forward '
                  'and steady the collarbone.'),
    'delt_front': ('Front shoulder', None),
    'delt_side': ('Side shoulder', 'Gives the shoulders their width.'),
    'delt_rear': ('Rear shoulder', None),
    'rotator_cuff': ('Rotator cuff', 'Four small muscles that keep the shoulder joint centred and turn the arm.'),
    'traps_upper': ('Upper traps', None),
    'traps_mid': ('Middle traps', None),
    'traps_lower': ('Lower traps', None),
    'lats': ('Lats', 'The widest muscles of the back: they pull the arms down and back.'),
    'teres_major': ('Lat helper', 'A small muscle that helps the lats pull the arm down and back.'),
    'rhomboids': ('Between the shoulder blades', 'Pull the shoulder blades toward the spine.'),
    'serratus': ('Side of the ribs', 'Wraps around the ribs and swings the shoulder blade so you can reach overhead.'),
    'biceps': ('Biceps', None),
    'brachialis': ('Under the biceps', 'Bends the elbow whichever way the palm faces.'),
    'brachioradialis': ('Top of the forearm', 'Bends the elbow, strongest with the thumb up.'),
    'forearm_flexors': ('Grip muscles', 'Bend the wrist and the fingers: every grip uses them.'),
    'forearm_extensors': ('Back of the forearm', 'They hold the wrist up in every hard grip, so gripping trains them too.'),
    'triceps_long': ('Triceps (long part)', 'It also reaches the shoulder, so exercises with the arms overhead stretch and train it.'),
    'triceps_short': ('Triceps (outer & deep parts)', None),
    'rectus_abdominis': ('Abs', None),
    'obliques': ('Obliques', 'The sides of the waist: they twist and bend the trunk.'),
    'transversus': ('Deep core', 'Wraps around the belly like a corset and tightens when you brace.'),
    'quadratus_lumborum': ('Deep lower back', 'Bends the trunk to the side and steadies the lower back.'),
    'erectors': ('Back muscles along the spine', 'Keep the back straight when you lift and bend. Their neck parts work with '
                 'the back of the neck.'),
    'multifidus': ('Deep spine steadiers', 'Hold each bone of the spine steady.'),
    'glute_max': ('Big glute', None),
    'glute_med': ('Side glutes', 'They keep your hips level every time you stand on one leg.'),
    'tfl': ('Front of the hip & IT band', 'Lifts the leg forward and out, and tightens the band down the outside of the thigh.'),
    'deep_rotators': ('Deep hip muscles', 'Small muscles under the glutes that turn the leg out and steady the hip.'),
    'hip_flexors': ('Hip flexors', 'Lift the knee toward the chest. The psoas lies deep behind the belly; only a small part '
                    'reaches the surface, in the groin.'),
    'rectus_femoris': ('Middle quad', 'The only quad that also crosses the hip.'),
    'vasti': ('Quads', 'The three big muscles on the front of the thigh that straighten the knee.'),
    'sartorius': ("Tailor's muscle", 'The longest muscle in the body: it lifts and turns the leg out, and helps bend the knee.'),
    'hamstrings': ('Hamstrings', None),
    'adductors': ('Inner thighs', None),
    'gastrocnemius': ('Upper calf', 'It crosses the knee, so it works best with the knee straight.'),
    'soleus': ('Lower calf', 'Works hardest when the knee is bent.'),
    'deep_calf': ('Arch muscles', 'Deep in the calf: they hold up the arch and press the toes into the ground.'),
    'popliteus': ('Back of the knee', 'Unlocks the straight knee so it can start to bend.'),
    'tibialis_anterior': ('Shin muscles', 'Lift the front of the foot so your toes clear the ground.'),
    'fibularis': ('Outer shin', 'Turn the sole outward and stop the ankle rolling.'),
    'foot_intrinsics': ('Foot muscles', 'Small muscles in the foot that shape the arch and keep the toes long and spread.'),
    'pelvic_floor': ('Pelvic floor', 'A sling of muscle across the bottom of the pelvis that holds up the organs and controls '
                     'the bladder and bowel.'),
    'neck_flexors': ('Front of the neck', None),
    'neck_extensors': ('Back of the neck', 'Long muscles from the upper back to the skull, and small ones under the skull that '
                       'fine-tune the head\'s position.'),
    'deep_neck_flexors': ('Deep front of the neck', 'They hold the neck\'s natural curve from the front. A slow chin nod trains them.'),
    'hyoid': ('Throat muscles', 'They move the throat for swallowing and speaking; a chin tuck against resistance trains them.'),
    'deep_spine': ('Deep spine muscles', 'Short muscles between the bones of the spine that steady and sense each one.'),
    'diaphragm': ('Breathing-in muscles', 'The diaphragm pulls air in. With the belly muscles it also braces the spine when '
                  'you lift something heavy.'),
    'breathing_out': ('Breathing-out muscles', 'Breathing out at rest needs no effort. These muscles work when you breathe out hard.'),
    'forearm_rotators': ('Forearm turners', 'Turn the palm down and up.'),
    'thumb_extensors': ('Thumb straighteners', 'Open the thumb away from the hand.'),
    'thenar': ('Thumb pad', 'The ball of the thumb and the thumb web: they move and clamp the thumb in every pinch.'),
    'hand_intrinsics': ('Hand muscles', 'Spread and close the fingers, and cup the palm.'),
}
for _t in TARGETS:
    _name, _note = PLAIN_TARGETS[_t['id']]
    _t['aka'] = _t['name'] if _t['name'] != _name else None
    _t['name'] = _name
    _t['note'] = _note

# Everyday labels for the movement patterns, shown in lists and on the exercise card
MOVEMENT = dict(
    horizontal_push='Push forward', incline_push='Push up and forward', vertical_push='Push overhead',
    horizontal_pull='Pull toward you', vertical_pull='Pull down', shoulder_extension='Arms down and back',
    horizontal_adduction='Arms across the body', horizontal_abduction='Arms back', abduction='Arms out to the side',
    external_rotation='Turn the arm out', elevation='Shrug', scapular_protraction='Shoulder blades forward',
    scapular_upward_rotation='Reach overhead', elbow_flexion='Bend the elbow', elbow_extension='Straighten the elbow',
    wrist_flexion='Bend the wrist', wrist_extension='Lift the wrist', forearm_rotation='Turn the forearm', grip='Grip',
    finger_extension='Open the fingers', finger_abduction='Spread the fingers', carry='Carry',
    squat='Squat', lunge='Lunge', hip_hinge='Bend at the hips', hip_extension='Hips forward', hip_flexion='Lift the knee',
    hip_abduction='Leg out to the side', hip_adduction='Legs together', hip_external_rotation='Turn the leg out',
    knee_flexion='Bend the knee', knee_extension='Straighten the knee', plantar_flexion='Up on the toes',
    dorsiflexion='Lift the front of the foot', foot_inversion='Turn the sole in', foot_eversion='Turn the sole out',
    foot_arch='Lift the arch', toe_control='Toe control', toe_flexion='Curl the toes',
    flexion='Curl the trunk', spinal_flexion='Curl the trunk', anti_extension='Keep the back from arching',
    anti_rotation='Resist twisting', anti_lateral_flexion='Resist leaning sideways',
    neck_flexion='Neck forward', neck_extension='Neck back', breathing='Breathing', pelvic_floor='Pelvic floor squeeze',
)

# ------------------------------------------------------------------ exercises
def E(id, name, equipment, pattern, mechanic, level, muscles, cues, summary, aliases=(), lab=None, studies=()):
    return dict(id=id, name=name, aliases=list(aliases), equipment=equipment, pattern=pattern, movement=MOVEMENT[pattern],
                mechanic=mechanic, level=level,
                muscles=[dict(target=t, role=r) for t, r in muscles], cues=cues, summary=summary, lab=lab, studies=list(studies))

EXERCISES = [
    # chest
    E('barbell-bench-press', 'Barbell Bench Press', ['barbell', 'bench'], 'horizontal_push', 'compound', 'intermediate',
      [('pec_mid', P), ('pec_upper', S), ('delt_front', S), ('triceps_short', S), ('triceps_long', S), ('serratus', X)],
      ['Shoulder blades pinned back and down', 'Bar touches the lower chest, forearms vertical', 'Drive feet into the floor'],
      'The classic heavy chest press: your chest and the front of your shoulders work close to their limit, and your triceps finish the push.', ['bench', 'flat bench'], 'bench-press'),
    E('incline-dumbbell-press', 'Incline Dumbbell Press', ['dumbbells', 'bench'], 'incline_push', 'compound', 'beginner',
      [('pec_upper', P), ('pec_mid', S), ('delt_front', S), ('triceps_short', S)],
      ['Bench at 15–30°', 'Elbows about 45° from the torso', 'Lower until a deep chest stretch'],
      'A slightly raised bench puts more of the work on your upper chest, without handing it all to the shoulders.', ['incline press']),
    E('dumbbell-bench-press', 'Dumbbell Bench Press', ['dumbbells', 'bench'], 'horizontal_push', 'compound', 'beginner',
      [('pec_mid', P), ('pec_upper', S), ('delt_front', S), ('triceps_short', S)],
      ['Let the dumbbells travel slightly wider than a bar', 'Control the stretch at the bottom'],
      'Freer path and a deeper stretch than the barbell version.'),
    E('cable-fly', 'Cable Fly', ['cable'], 'horizontal_adduction', 'isolation', 'beginner',
      [('pec_mid', P), ('pec_upper', S), ('delt_front', S)],
      ['Soft, fixed elbows', 'Hug a barrel; squeeze hands together'], 'Constant tension through the whole arc, including the stretched position.'),
    E('low-to-high-cable-fly', 'Low-to-High Cable Fly', ['cable'], 'horizontal_adduction', 'isolation', 'beginner',
      [('pec_upper', P), ('delt_front', S), ('pec_mid', S)],
      ['Pulleys low, hands finish at chin height'], 'Line of pull matches the upward-running upper chest fibres.'),
    E('push-up', 'Push-Up', ['bodyweight'], 'horizontal_push', 'compound', 'beginner',
      [('pec_mid', P), ('delt_front', S), ('triceps_short', S), ('serratus', S), ('rectus_abdominis', X), ('transversus', X)],
      ['Body in one straight line', 'Push the floor away at the top to spread the shoulder blades'], 'A press with your own bodyweight that also trains the muscles around your ribs and your core.', ['pushup', 'press-up']),
    E('chest-dip', 'Chest Dip', ['dip_bars'], 'vertical_push', 'compound', 'intermediate',
      [('pec_mid', P), ('triceps_short', P), ('delt_front', S), ('triceps_long', S)],
      ['Lean the torso forward', 'Descend until the shoulder is just below the elbow'], 'Biases the lower chest; demanding on the front of the shoulder.', ['dips']),
    E('machine-chest-press', 'Machine Chest Press', ['machine'], 'horizontal_push', 'compound', 'beginner',
      [('pec_mid', P), ('delt_front', S), ('triceps_short', S), ('pec_upper', S)],
      ['Handles at mid-chest', 'Full stretch, then press until the arms are straight'], 'A steady chest press: the machine guides the path, so you can push hard safely.'),
    # shoulders
    E('overhead-press', 'Overhead Press', ['barbell'], 'vertical_push', 'compound', 'intermediate',
      [('delt_front', P), ('delt_side', P), ('triceps_short', S), ('triceps_long', S), ('pec_upper', S), ('traps_upper', X), ('serratus', X),
       ('traps_lower', X), ('rectus_abdominis', X), ('glute_max', X)],
      ['Glutes tight, ribs down', 'Head back, then through once the bar passes', 'Shrug up at the top'],
      'The classic standing press: the front and side of your shoulders drive the bar up together, and your triceps finish it overhead.', ['ohp', 'military press', 'press militar', 'shoulder press'], 'overhead-press'),
    E('seated-dumbbell-press', 'Seated Dumbbell Shoulder Press', ['dumbbells', 'bench'], 'vertical_push', 'compound', 'beginner',
      [('delt_front', P), ('delt_side', S), ('triceps_short', S), ('pec_upper', S)],
      ['Back supported, elbows slightly forward'], 'Sitting with your back supported makes the press steadier, so you can lift more; dumbbells make the front of the shoulders work harder.'),
    E('arnold-press', 'Arnold Press', ['dumbbells'], 'vertical_push', 'compound', 'intermediate',
      [('delt_front', P), ('delt_side', S), ('triceps_short', S)], ['Turn the palms from facing you to facing forward as you press'], 'A shoulder press that starts with the palms facing you, so the front of the shoulders works through a longer path.'),
    E('cable-lateral-raise', 'Cable Lateral Raise', ['cable'], 'abduction', 'isolation', 'beginner',
      [('delt_side', P), ('traps_upper', S), ('delt_front', S), ('serratus', X), ('rotator_cuff', X)],
      ['Pulley at hand height or lower, cable behind the body', 'Lead with the elbow'],
      'Keeps tension at the bottom of the arc where dumbbells go slack.', ['side raise', 'lateral raise']),
    E('dumbbell-lateral-raise', 'Dumbbell Lateral Raise', ['dumbbells'], 'abduction', 'isolation', 'beginner',
      [('delt_side', P), ('traps_upper', S), ('delt_front', S), ('rotator_cuff', X), ('serratus', X)],
      ['Slight forward lean', 'Raise to shoulder height, pinkies not higher than thumbs'], 'The go-to builder for shoulder width.', ['side raise'], 'lateral-raise'),
    E('front-raise', 'Front Raise', ['dumbbells'], 'flexion', 'isolation', 'beginner',
      [('delt_front', P), ('pec_upper', S), ('serratus', X)], ['Raise to eye level, no swing'], "Works the front of the shoulders directly; if you already do presses, you don't need much of it."),
    E('upright-row', 'Wide-Grip Upright Row', ['barbell'], 'abduction', 'compound', 'intermediate',
      [('delt_side', P), ('traps_upper', P), ('biceps', S), ('brachioradialis', S)],
      ['Hands outside shoulder width', 'Stop when elbows reach shoulder height'], 'Works the side of the shoulders and the upper traps together.'),
    E('reverse-pec-deck', 'Reverse Pec Deck', ['machine'], 'horizontal_abduction', 'isolation', 'beginner',
      [('delt_rear', P), ('traps_mid', S), ('rhomboids', S), ('rotator_cuff', S)],
      ['Arms about 90° from the torso', 'Sweep wide, do not squeeze the shoulder blades early'], 'The most direct exercise for the rear of the shoulders.', ['rear delt fly']),
    E('face-pull', 'Face Pull', ['cable', 'rope'], 'horizontal_pull', 'compound', 'beginner',
      [('delt_rear', P), ('traps_mid', P), ('rotator_cuff', S), ('rhomboids', S), ('traps_lower', S)],
      ['Pull to the eyebrows, thumbs back', 'Finish with the hands turned back, beside the ears'], 'Works the rear of the shoulders, the middle traps and the small muscles that turn the arm out, all in one move.'),
    E('cable-external-rotation', 'Cable External Rotation', ['cable'], 'external_rotation', 'isolation', 'beginner',
      [('rotator_cuff', P), ('delt_rear', S)], ['Towel under the elbow, turn the forearm out slowly'], 'Strengthens the rotator cuff muscles that turn the arm outward and protect the shoulder.'),
    # back
    E('pull-up', 'Pull-Up', ['pull_up_bar'], 'vertical_pull', 'compound', 'intermediate',
      [('lats', P), ('teres_major', S), ('biceps', S), ('brachialis', S), ('brachioradialis', S), ('rhomboids', S), ('traps_lower', S), ('rectus_abdominis', X)],
      ['Start from a dead hang, pull the shoulder blades down first', 'Drive elbows to the ribs'],
      'Pulling your own bodyweight up to a bar: the lats lead and the arms finish.', ['pullup', 'dominada'], 'pull-up'),
    E('chin-up', 'Chin-Up', ['pull_up_bar'], 'vertical_pull', 'compound', 'intermediate',
      [('lats', P), ('biceps', P), ('brachialis', S), ('teres_major', S), ('rhomboids', S)],
      ['Palms facing you, shoulder-width'], 'A pull-up with the palms facing you: similar back work, more biceps.', ['chinup']),
    E('lat-pulldown', 'Lat Pulldown', ['cable', 'machine'], 'vertical_pull', 'compound', 'beginner',
      [('lats', P), ('teres_major', S), ('biceps', S), ('rhomboids', S), ('traps_lower', S)],
      ['Grip a little wider than shoulders', 'Pull to the upper chest, slight lean back'], 'Scalable vertical pull; grip width matters less than full range.'),
    E('straight-arm-pulldown', 'Straight-Arm Pulldown', ['cable'], 'shoulder_extension', 'isolation', 'beginner',
      [('lats', P), ('teres_major', S), ('triceps_long', S)], ['Arms long, sweep the bar to the thighs'], 'Trains the lats with straight arms, so the biceps stay out of it.'),
    E('barbell-row', 'Barbell Row', ['barbell'], 'horizontal_pull', 'compound', 'intermediate',
      [('lats', P), ('rhomboids', P), ('traps_mid', P), ('delt_rear', S), ('biceps', S), ('brachialis', S), ('erectors', X), ('hamstrings', X), ('glute_max', X)],
      ['Bend forward from the hips to about 45°', 'Row to the lower ribs'], 'A heavy pull toward your body while bent forward, so your lower back and hamstrings also work to hold the position.', ['bent-over row']),
    E('chest-supported-row', 'Chest-Supported Row', ['dumbbells', 'bench'], 'horizontal_pull', 'compound', 'beginner',
      [('traps_mid', P), ('rhomboids', P), ('lats', P), ('delt_rear', S), ('biceps', S)],
      ['Chest on an incline bench', 'Pull the elbows back, pause'], 'Upper-back focus with no lower-back fatigue.'),
    E('seated-cable-row', 'Seated Cable Row', ['cable'], 'horizontal_pull', 'compound', 'beginner',
      [('lats', P), ('rhomboids', P), ('traps_mid', S), ('biceps', S), ('delt_rear', S)], ['Tall chest, elbows close'], 'Smooth, constant-tension row.'),
    E('single-arm-dumbbell-row', 'Single-Arm Dumbbell Row', ['dumbbells', 'bench'], 'horizontal_pull', 'compound', 'beginner',
      [('lats', P), ('rhomboids', S), ('traps_mid', S), ('biceps', S), ('delt_rear', S)], ['Pull the elbow toward the hip'], 'One arm at a time lets each side of your back move through a long, full path.'),
    E('barbell-shrug', 'Barbell Shrug', ['barbell'], 'elevation', 'isolation', 'beginner',
      [('traps_upper', P), ('forearm_flexors', X)], ['Straight up, no rolling', 'Pause at the top'], 'Direct upper-trap work.', ['shrug']),
    E('prone-y-raise', 'Prone Y-Raise', ['dumbbells', 'bench'], 'scapular_upward_rotation', 'isolation', 'beginner',
      [('traps_lower', P), ('traps_mid', S), ('delt_side', S), ('serratus', S)], ['Thumbs up, arms in a Y'], 'Targets the often-weak lower traps.'),
    E('back-extension', 'Back Extension', ['hyperextension_bench'], 'hip_extension', 'compound', 'beginner',
      [('erectors', P), ('glute_max', P), ('hamstrings', S), ('multifidus', S), ('deep_spine', S)], ['Bend at the hips and keep your back straight'],
      'Raising your upper body from a bent-forward position works your lower back, glutes and hamstrings; on a 45° bench the hamstrings do more. The deep back muscles work close to their maximum.',
      studies=['bourne-2017', 'ekstrom-2008']),
    # arms
    E('barbell-curl', 'Barbell Curl', ['barbell'], 'elbow_flexion', 'isolation', 'beginner',
      [('biceps', P), ('brachialis', P), ('brachioradialis', S), ('forearm_flexors', X)], ['Elbows pinned, no hip swing'], 'The heaviest curl.', ['curl']),
    E('incline-dumbbell-curl', 'Incline Dumbbell Curl', ['dumbbells', 'bench'], 'elbow_flexion', 'isolation', 'beginner',
      [('biceps', P), ('brachialis', S), ('brachioradialis', S)], ['Arms hang behind the torso', 'Curl without moving the elbow forward'],
      'Starts the biceps at a long length (shoulder extended).'),
    E('preacher-curl', 'Preacher Curl', ['ez_bar', 'bench'], 'elbow_flexion', 'isolation', 'beginner',
      [('biceps', P), ('brachialis', P), ('brachioradialis', S)], ['Full stretch at the bottom, no bounce'], 'Hardest at the bottom, where the biceps is long.'),
    E('hammer-curl', 'Hammer Curl', ['dumbbells'], 'elbow_flexion', 'isolation', 'beginner',
      [('brachioradialis', P), ('brachialis', P), ('biceps', S)], ['Neutral grip, thumbs up'], 'Curling with the thumbs up shifts work to the muscles under the biceps and on top of the forearm.'),
    E('rope-pushdown', 'Rope Pushdown', ['cable', 'rope'], 'elbow_extension', 'isolation', 'beginner',
      [('triceps_short', P), ('triceps_long', S)], ['Elbows at your sides', 'Spread the rope at the bottom'], 'The outer and deep parts of the triceps do most of the work.', ['triceps pushdown']),
    E('overhead-cable-extension', 'Overhead Cable Extension', ['cable', 'rope'], 'elbow_extension', 'isolation', 'beginner',
      [('triceps_long', P), ('triceps_short', S)], ['Elbows by the ears', 'Let the hands travel deep behind the head'],
      'With the arms overhead, the long part of the triceps works on a stretch; in a 2023 study it built more triceps than pushdowns.'),
    E('close-grip-bench-press', 'Close-Grip Bench Press', ['barbell', 'bench'], 'horizontal_push', 'compound', 'intermediate',
      [('triceps_short', P), ('pec_mid', P), ('triceps_long', S), ('delt_front', S)], ['Hands shoulder-width', 'Elbows tucked'], 'Heavy triceps loading.'),
    E('skull-crusher', 'EZ-Bar Skull Crusher', ['ez_bar', 'bench'], 'elbow_extension', 'isolation', 'intermediate',
      [('triceps_long', P), ('triceps_short', P)], ['Lower the bar behind the head, not to the forehead'], 'Long-head friendly when the bar goes behind the head.'),
    E('wrist-curl', 'Wrist Curl', ['dumbbells'], 'wrist_flexion', 'isolation', 'beginner',
      [('forearm_flexors', P)], ['Forearms on a bench, full range'], 'Works the muscles on the palm side of the forearm, for a stronger grip and bigger forearms.'),
    E('reverse-wrist-curl', 'Reverse Wrist Curl', ['dumbbells'], 'wrist_extension', 'isolation', 'beginner',
      [('forearm_extensors', P), ('brachioradialis', S)], ['Palms down, slow lowering'], 'Works the muscles on the back of the forearm, to balance wrist curls.'),
    E('farmers-carry', "Farmer's Carry", ['dumbbells'], 'carry', 'compound', 'beginner',
      [('forearm_flexors', P), ('traps_upper', P), ('obliques', S), ('quadratus_lumborum', S), ('glute_med', X), ('transversus', X)],
      ['Tall posture, short quick steps'], 'Grip, traps and trunk stability in one.', ['farmer walk']),
    E('dumbbell-pronation-supination', 'Dumbbell Pronation & Supination', ['dumbbell', 'bench'], 'forearm_rotation', 'isolation', 'beginner',
      [('forearm_rotators', P), ('biceps', S), ('brachioradialis', S), ('forearm_flexors', X), ('forearm_extensors', X)],
      ['Forearm on the bench, wrist past the edge', 'Hold one end of the dumbbell (or a hammer)',
       'Turn the palm down, then up, slowly; the further the grip from the weight, the harder'],
      'Turning the palm down and up against a weight trains the forearm muscles that curls and presses miss.',
      ['pronation', 'supination', 'forearm rotation', 'hammer rotation', 'lever rotation'],
      studies=['gordon-2004', 'basmajian-travill-1961', 'travill-basmajian-1961']),
    E('plate-pinch', 'Plate Pinch Hold', ['plates'], 'grip', 'isolation', 'beginner',
      [('thenar', P), ('forearm_flexors', P), ('hand_intrinsics', S), ('forearm_extensors', X)],
      ['Two smooth plates together, smooth sides out', 'Fingers flat on one side, thumb on the other',
       'Hold for time with the arm straight at your side'],
      "Pinching plates together trains the thumb's clamp and the small muscles that hold the fingers steady.",
      ['pinch grip', 'pinch', 'thumb', 'plate hold'], studies=['cooney-1985', 'date-2024']),
    E('band-finger-extension', 'Band Finger Extension', ['band'], 'finger_extension', 'isolation', 'beginner',
      [('forearm_extensors', P), ('thumb_extensors', P), ('hand_intrinsics', S)],
      ['Rubber band round the fingertips and thumb', 'Open the hand wide, hold a second, close slowly'],
      'Opening the hand against a band trains the muscles that straighten your fingers and thumb, balancing all your gripping.',
      ['finger extension', 'rubber band', 'hand opening'], studies=['cooney-1985', 'hagg-1997', 'van-elk-2004']),
    E('band-finger-spread', 'Finger Spread & Squeeze', ['band'], 'finger_abduction', 'isolation', 'beginner',
      [('hand_intrinsics', P), ('thenar', S)],
      ['Band round the straight fingers: spread them apart and hold', 'Then squeeze a folded towel between straight fingers'],
      'Spreading the fingers against a band works the small muscles between them; squeezing a towel works the ones that close them.',
      ['finger abduction', 'finger adduction', 'interossei', 'hand intrinsics']),
    E('hand-gripper', 'Hand Gripper Squeeze', ['gripper'], 'grip', 'isolation', 'beginner',
      [('forearm_flexors', P), ('hand_intrinsics', S), ('thenar', S), ('forearm_extensors', X)],
      ['Gripper deep in the palm', 'Close fully and pause; open slowly'],
      'Squeezing a gripper trains the finger muscles that close the hand, while the back of the forearm holds the wrist steady.',
      ['gripper', 'grip trainer', 'crush grip', 'grip'], studies=['hagg-1997']),
    # core
    E('cable-crunch', 'Cable Crunch', ['cable', 'rope'], 'spinal_flexion', 'isolation', 'beginner',
      [('rectus_abdominis', P), ('obliques', S)], ['Curl the ribs toward the hips; keep the hips still'], 'An ab curl you can add weight to.'),
    E('hanging-leg-raise', 'Hanging Leg Raise', ['pull_up_bar'], 'hip_flexion', 'compound', 'intermediate',
      [('rectus_abdominis', P), ('hip_flexors', P), ('obliques', S), ('sartorius', S), ('rectus_femoris', S), ('forearm_flexors', X), ('lats', X)],
      ['Curl the hips up at the top'], 'Works the abs and the hip flexors together.', studies=['andersson-1997']),
    E('plank', 'Plank', ['bodyweight'], 'anti_extension', 'isometric', 'beginner',
      [('rectus_abdominis', P), ('transversus', P), ('obliques', S), ('glute_max', X), ('serratus', X), ('delt_front', X)], ['Squeeze glutes, ribs down'], 'Holding a straight line trains your core to stop your lower back from sagging.'),
    E('side-plank', 'Side Plank', ['bodyweight'], 'anti_lateral_flexion', 'isometric', 'beginner',
      [('obliques', P), ('quadratus_lumborum', P), ('glute_med', S), ('transversus', S)], ['Hips high, body straight'], 'Holding a sideways line trains the sides of your waist.'),
    E('pallof-press', 'Pallof Press', ['cable'], 'anti_rotation', 'isometric', 'beginner',
      [('obliques', P), ('transversus', P), ('rectus_abdominis', S), ('quadratus_lumborum', S)], ['Press out and resist the twist'], 'Core work where you stop a band from twisting you.'),
    E('ab-wheel-rollout', 'Ab Wheel Rollout', ['ab_wheel'], 'anti_extension', 'compound', 'intermediate',
      [('rectus_abdominis', P), ('obliques', S), ('lats', S), ('transversus', S)], ['Keep the lower back from sagging'], 'Very hard work for the abs, mostly as they stop you sagging while you roll out.'),
    E('dead-bug', 'Dead Bug', ['bodyweight'], 'anti_extension', 'isolation', 'beginner',
      [('transversus', P), ('rectus_abdominis', S), ('hip_flexors', S)], ['Lower back stays on the floor'], 'Motor-control drill for the deep core.'),
    # legs
    E('back-squat', 'Back Squat', ['barbell', 'rack'], 'squat', 'compound', 'intermediate',
      [('vasti', P), ('glute_max', P), ('adductors', P), ('rectus_femoris', S), ('erectors', X), ('hamstrings', X), ('soleus', X), ('rectus_abdominis', X)],
      ['Brace, then sit between the hips', 'Knees track over the toes', 'Drive up through the mid-foot'],
      'Your quads, glutes and inner thighs drive the lift; squatting deeper brings in more glutes.', ['squat', 'sentadilla'], 'back-squat'),
    E('front-squat', 'Front Squat', ['barbell', 'rack'], 'squat', 'compound', 'advanced',
      [('vasti', P), ('glute_max', S), ('adductors', S), ('rectus_femoris', S), ('erectors', S), ('rectus_abdominis', X)], ['Elbows high, torso upright'], 'More upright torso, more quad bias.'),
    E('leg-press', 'Leg Press', ['machine'], 'squat', 'compound', 'beginner',
      [('vasti', P), ('glute_max', S), ('adductors', S), ('rectus_femoris', S)], ['Lower until the hips start to tuck, then press'], 'Heavy leg work with low spinal load.'),
    E('bulgarian-split-squat', 'Bulgarian Split Squat', ['dumbbells', 'bench'], 'lunge', 'compound', 'intermediate',
      [('vasti', P), ('glute_max', P), ('adductors', S), ('rectus_femoris', S), ('glute_med', X)], ['Rear foot on a bench', 'Lean forward slightly for more glute'], 'Unilateral squat with a long glute stretch.'),
    E('walking-lunge', 'Walking Lunge', ['dumbbells'], 'lunge', 'compound', 'beginner',
      [('vasti', P), ('glute_max', P), ('adductors', S), ('glute_med', S), ('rectus_femoris', S), ('hamstrings', X)], ['Long steps, back knee kisses the floor'], 'Quads and glutes with balance demand.'),
    E('step-up', 'Step-Up', ['dumbbells', 'box'], 'lunge', 'compound', 'beginner',
      [('vasti', P), ('glute_max', P), ('glute_med', X)], ['Drive through the front heel, do not push off the back foot'], 'Simple unilateral leg strength.'),
    E('leg-extension', 'Leg Extension', ['machine'], 'knee_extension', 'isolation', 'beginner',
      [('rectus_femoris', P), ('vasti', P)], ['Lean back a little to stretch rectus femoris', 'Pause at the top'], 'The only quad exercise that loads rectus femoris fully.'),
    E('romanian-deadlift', 'Romanian Deadlift', ['barbell'], 'hip_hinge', 'compound', 'intermediate',
      [('hamstrings', P), ('glute_max', P), ('erectors', S), ('adductors', S), ('forearm_flexors', X), ('traps_upper', X), ('lats', X)],
      ['Soft knees, push the hips back', 'Bar slides down the thighs', 'Stop when the hamstrings are fully stretched'],
      'Hamstrings and glutes loaded at long lengths.', ['rdl', 'peso muerto rumano'], 'romanian-deadlift'),
    E('deadlift', 'Conventional Deadlift', ['barbell'], 'hip_hinge', 'compound', 'advanced',
      [('glute_max', P), ('hamstrings', P), ('erectors', P), ('vasti', S), ('adductors', S), ('traps_upper', S), ('lats', S), ('forearm_flexors', S),
       ('rectus_abdominis', X), ('quadratus_lumborum', X)],
      ['Bar over mid-foot', 'Push the floor away, then drive the hips through'], 'Lifting a heavy bar from the floor works the whole back of the body: back, glutes and hamstrings.', ['deadlift', 'peso muerto']),
    E('good-morning', 'Good Morning', ['barbell'], 'hip_hinge', 'compound', 'advanced',
      [('hamstrings', P), ('erectors', P), ('glute_max', P)], ['Bar on the upper back, bend at the hips with soft knees'], 'Bending forward at the hips with a bar on your back, which loads the hamstrings and lower back.'),
    E('hip-thrust', 'Barbell Hip Thrust', ['barbell', 'bench'], 'hip_extension', 'compound', 'beginner',
      [('glute_max', P), ('hamstrings', S), ('vasti', S), ('glute_med', S), ('adductors', S), ('erectors', X)],
      ['Shoulders on the bench, chin tucked', 'At the top, tuck your hips under'],
      'The most direct glute exercise: your glutes work about twice as hard as in a squat, most of all near the top.', ['hip thrust'], 'hip-thrust'),
    E('kettlebell-swing', 'Kettlebell Swing', ['kettlebell'], 'hip_hinge', 'compound', 'intermediate',
      [('glute_max', P), ('hamstrings', P), ('erectors', S), ('rectus_abdominis', X), ('forearm_flexors', X), ('delt_front', X)],
      ['Swing the bell back between your legs, then snap the hips forward'], 'A fast, powerful hip snap that swings the bell up.'),
    E('seated-leg-curl', 'Seated Leg Curl', ['machine'], 'knee_flexion', 'isolation', 'beginner',
      [('hamstrings', P), ('gastrocnemius', S), ('popliteus', S), ('sartorius', X)], ['Lean forward to stretch the hamstrings more'],
      'Trains the hamstrings at long lengths; grew them more than lying curls in a 2021 trial.', studies=['maeo-2021']),
    E('lying-leg-curl', 'Lying Leg Curl', ['machine'], 'knee_flexion', 'isolation', 'beginner',
      [('hamstrings', P), ('gastrocnemius', S), ('popliteus', S)], ['Hips pinned down'], 'Bending the knee against a pad while lying face down, to work the hamstrings.'),
    E('nordic-curl', 'Nordic Curl', ['bodyweight'], 'knee_flexion', 'isolation', 'advanced',
      [('hamstrings', P), ('gastrocnemius', S), ('popliteus', S), ('glute_max', X)], ['Lower as slowly as you can'],
      'Very hard hamstring work as you lower yourself slowly; the inner hamstring does the most.', studies=['bourne-2017']),
    E('cable-hip-abduction', 'Cable Hip Abduction', ['cable'], 'hip_abduction', 'isolation', 'beginner',
      [('glute_med', P), ('tfl', S), ('glute_max', S)], ['Slight forward lean, lead with the heel'],
      'Direct glute medius and minimus work.', studies=['moore-2020']),
    E('hip-adduction-machine', 'Hip Adduction Machine', ['machine'], 'hip_adduction', 'isolation', 'beginner',
      [('adductors', P)], ['Open wide, squeeze in'], 'Works the inner thighs directly.'),
    E('standing-calf-raise', 'Standing Calf Raise', ['machine'], 'plantar_flexion', 'isolation', 'beginner',
      [('gastrocnemius', P), ('soleus', P), ('deep_calf', S), ('fibularis', S), ('foot_intrinsics', X)], ['Full stretch at the bottom, pause'],
      'With straight knees, both the upper and the lower calf work.', ['calf raise'], studies=['kulig-2004']),
    E('seated-calf-raise', 'Seated Calf Raise', ['machine'], 'plantar_flexion', 'isolation', 'beginner',
      [('soleus', P), ('gastrocnemius', S), ('deep_calf', S)], ['Knees bent 90°'], 'Bent knees shift the work to the lower calf.'),
    E('tibialis-raise', 'Tibialis Raise', ['bodyweight'], 'dorsiflexion', 'isolation', 'beginner',
      [('tibialis_anterior', P)], ['Back against a wall, lift the toes'], 'Shin strength for the ankles and knees.'),
    E('neck-curl', 'Plate Neck Curl', ['plate', 'bench'], 'neck_flexion', 'isolation', 'beginner',
      [('neck_flexors', P)], ['Light load, slow range'], 'Directly trains the muscles at the front of the neck.'),
    E('neck-extension', 'Prone Neck Extension', ['plate', 'bench'], 'neck_extension', 'isolation', 'beginner',
      [('neck_extensors', P), ('traps_upper', S)], ['Light load, chin tucked'], 'Directly trains the muscles at the back of the neck.'),
    E('hanging-knee-raise', 'Hanging Knee Raise', ['pull_up_bar'], 'hip_flexion', 'compound', 'beginner',
      [('hip_flexors', P), ('rectus_abdominis', S), ('sartorius', S), ('forearm_flexors', X)], ['Knees to chest, no swing'],
      'Easier version of the leg raise.', studies=['andersson-1997']),
    # hips, deep hip and groin
    E('side-lying-hip-abduction', 'Side-Lying Hip Abduction', ['bodyweight'], 'hip_abduction', 'isolation', 'beginner',
      [('glute_med', P), ('tfl', S), ('deep_rotators', S)],
      ['Bottom knee bent, top leg straight and in line with the body', 'Lead with the heel; turn the toes slightly up to bring in the deep hip muscles'],
      'Lifting the top leg while lying on your side works the side glutes more than other common floor exercises.', ['side leg raise'], studies=['distefano-2009', 'kim-2026', 'moore-2020']),
    E('clamshell', 'Clamshell', ['band'], 'hip_external_rotation', 'isolation', 'beginner',
      [('glute_med', P), ('deep_rotators', P), ('glute_max', S)],
      ['Hips stacked, heels together', 'Open the knee without rolling the hips back'],
      'Works the glutes and the deep hip muscles, with little help from the front of the hip.', ['clam', 'hip clam'], studies=['selkowitz-2013', 'kim-2026', 'distefano-2009']),
    E('lateral-band-walk', 'Lateral Band Walk', ['band'], 'hip_abduction', 'compound', 'beginner',
      [('glute_med', P), ('glute_max', S), ('tfl', X)],
      ['Band above the knees or at the feet', 'Half squat, step sideways without letting the knees cave'],
      'Stepping sideways against a band keeps the work on the glutes rather than the front of the hip.', ['monster walk', 'band side step'], studies=['selkowitz-2013']),
    E('side-plank-hip-abduction', 'Side Plank Hip Abduction', ['bodyweight'], 'hip_abduction', 'compound', 'intermediate',
      [('glute_med', P), ('glute_max', S), ('obliques', S), ('quadratus_lumborum', S), ('tfl', S)],
      ['Side plank on the forearm, hips high', 'Lift the top leg without letting the hips drop'],
      'In a large study this was the top exercise for the side glutes; both legs work.', studies=['boren-2011']),
    E('hip-hitch', 'Hip Hitch', ['box'], 'hip_abduction', 'isolation', 'beginner',
      [('glute_med', P), ('quadratus_lumborum', S)],
      ['Stand on one leg on a step, knee straight', 'Let the free hip drop, then lift it above level with the standing hip'],
      'Reaches high activity in every part of the glute medius and minimus.', ['pelvic drop'], studies=['moore-2020']),
    E('single-leg-rdl', 'Single-Leg Romanian Deadlift', ['dumbbells'], 'hip_hinge', 'compound', 'intermediate',
      [('glute_max', P), ('hamstrings', P), ('glute_med', S), ('adductors', S), ('erectors', S), ('foot_intrinsics', X)],
      ['Bend forward on one leg, the free leg reaching back', 'Hips square to the floor'],
      'Bending forward on one leg works the big and side glutes, which also keep your hips level.', ['single-leg deadlift'], studies=['distefano-2009']),
    E('single-leg-box-squat', 'Single-Leg Box Squat', ['box'], 'squat', 'compound', 'intermediate',
      [('vasti', P), ('glute_max', P), ('glute_med', P), ('adductors', S), ('rectus_femoris', S), ('foot_intrinsics', X)],
      ['Sit back to a box on one leg', 'Knee tracks over the middle toes'],
      'Strong glute medius and maximus demand on top of the quads.', ['pistol to box'], studies=['distefano-2009', 'boren-2011']),
    E('seated-hip-external-rotation', 'Seated Hip External Rotation', ['band'], 'hip_external_rotation', 'isolation', 'beginner',
      [('deep_rotators', P), ('glute_max', S), ('sartorius', X)],
      ['Sit tall, knees bent 90°, band around the ankle', 'Swing the foot inward against the band: the thigh turns out'],
      'Direct work for the small muscles under the glutes that turn the leg out.', ['hip external rotation'], studies=['hodges-2014']),
    E('lying-leg-raise', 'Lying Leg Raise', ['bodyweight'], 'hip_flexion', 'compound', 'beginner',
      [('hip_flexors', P), ('rectus_abdominis', S), ('rectus_femoris', S), ('sartorius', S)],
      ['Lower back pressed down', 'Lower both legs slowly, stop before the back arches'],
      'Leg lifts work the iliacus and sartorius harder than sit-ups do.', ['leg lift'], studies=['andersson-1997']),
    E('cable-hip-flexion', 'Standing Cable Hip Flexion', ['cable'], 'hip_flexion', 'isolation', 'beginner',
      [('hip_flexors', P), ('rectus_femoris', S), ('sartorius', S), ('tfl', S)],
      ['Ankle cuff, stand tall', 'Drive the knee up past hip height without leaning back'],
      'Loads the psoas and iliacus through their full range.'),
    E('copenhagen-adduction', 'Copenhagen Adduction', ['bench'], 'hip_adduction', 'compound', 'intermediate',
      [('adductors', P), ('obliques', X), ('glute_med', X)],
      ['Side plank with the top leg on a bench', 'Lift the hips with the top leg, lower the bottom leg slowly'],
      'One of the hardest inner-thigh exercises; a training plan built on it cut groin problems by 41%.', ['copenhagen plank'],
      studies=['serner-2014', 'haroy-2019']),
    E('band-hip-adduction', 'Band Hip Adduction', ['band'], 'hip_adduction', 'isolation', 'beginner',
      [('adductors', P)], ['Band anchored to the side', 'Sweep the leg across the body, control the return'],
      'Works the inner thighs hard with nothing more than a band.', studies=['serner-2014']),
    # lower leg and foot
    E('resisted-foot-adduction', 'Resisted Foot Adduction', ['band'], 'foot_inversion', 'isolation', 'beginner',
      [('deep_calf', P)], ['Seated, heel on the floor', 'Sweep the forefoot inward against the band; the knee stays still'],
      'The most targeted exercise for the deep muscle that holds up the arch of your foot.', ['foot inversion'], studies=['kulig-2004']),
    E('band-foot-eversion', 'Band Foot Eversion', ['band'], 'foot_eversion', 'isolation', 'beginner',
      [('fibularis', P)], ['Band around the forefoot', 'Turn the sole outward; the knee stays still'],
      'Works the outer shin muscles that stop the ankle from rolling.', ['ankle eversion'], studies=['mendez-rebolledo-2026']),
    E('short-foot', 'Short Foot', ['bodyweight'], 'foot_arch', 'isometric', 'beginner',
      [('foot_intrinsics', P)], ['Draw the ball of the foot toward the heel', 'The arch rises; toes stay long, do not curl them'],
      'Raises the arch with the small muscles of the sole.', ['short foot exercise'], studies=['gooding-2016', 'mulligan-2013']),
    E('toe-spread', 'Toe Spread-Out', ['bodyweight'], 'toe_control', 'isolation', 'beginner',
      [('foot_intrinsics', P)], ['Lift all the toes and spread them', 'Set the little toe down, then the big toe out and down'],
      'Works the small muscles in the sole of your foot about as hard as the short-foot exercise.', ['toe spread'], studies=['gooding-2016']),
    E('towel-toe-curl', 'Towel Toe Curl', ['towel'], 'toe_flexion', 'isolation', 'beginner',
      [('foot_intrinsics', P), ('deep_calf', S)], ['Heel down, scrunch a towel toward you with the toes'],
      'Strengthens the toe muscles you push off with.', ['towel scrunch']),
    # pelvic floor
    E('pelvic-floor-contraction', 'Pelvic Floor Contraction', ['bodyweight'], 'pelvic_floor', 'isometric', 'beginner',
      [('pelvic_floor', P), ('transversus', X)],
      ['Squeeze and lift as if stopping wind and urine', 'Keep breathing; hold up to 10 s and relax fully between reps'],
      'First-line training for the pelvic floor.', ['kegel', 'kegels', 'pelvic floor training'], studies=['dumoulin-2018']),
    # trunk: shoulder blade, deep back, neck and breathing
    E('push-up-plus', 'Knee Push-Up Plus', ['bodyweight'], 'scapular_protraction', 'isolation', 'beginner',
      [('serratus', P), ('pec_minor', S), ('pec_mid', X), ('triceps_short', X)],
      ['Knees down, hands under the shoulders, elbows straight', 'Let the chest sink between the shoulder blades',
       'Push the floor away until the upper back rounds slightly'],
      'The "plus" is the extra push at the top that wraps the shoulder blades around the ribs; it works the side-of-the-ribs muscle and the small chest muscle about equally.', aliases=['push-up plus', 'scapular push-up'],
      studies=['castelein-2016']),
    E('serratus-punch', 'Serratus Punch', ['dumbbell', 'bench'], 'scapular_protraction', 'isolation', 'beginner',
      [('serratus', P), ('pec_minor', S)],
      ['Lie on your back, arm straight up holding a light dumbbell', 'Punch toward the ceiling by lifting the shoulder blade',
       'Lower slowly without bending the elbow'],
      'Punching up while lying on your back works the side-of-the-ribs muscle harder than a push-up plus, with less help from the chest.', aliases=['supine serratus punch', 'scapular punch'], studies=['castelein-2016']),
    E('bird-dog', 'Bird Dog', ['bodyweight'], 'anti_rotation', 'isometric', 'beginner',
      [('multifidus', P), ('erectors', S), ('deep_spine', S), ('glute_max', S), ('obliques', X)],
      ['Hands under the shoulders, knees under the hips', 'Reach one arm and the opposite leg out, level with the trunk',
       'Keep the hips square; hold, then switch'],
      'A gentle hold for the back: reaching out an arm and the opposite leg works the deep back muscles at under half their maximum, far less than loaded back extensions.',
      aliases=['quadruped arm and leg raise'], studies=['ekstrom-2008']),
    E('chin-tuck', 'Chin Tuck', ['bodyweight'], 'neck_flexion', 'isolation', 'beginner',
      [('deep_neck_flexors', P), ('hyoid', S)],
      ['Lie on your back with the head level', 'Nod the chin in as if saying yes, without lifting the head',
       'Hold for 10 seconds; the front of the neck stays soft'],
      'A gentle nod that trains the deep muscles at the front of the neck; they work harder as the nod deepens.',
      aliases=['craniocervical flexion', 'deep neck flexor training'], studies=['falla-2003']),
    E('chin-tuck-against-resistance', 'Chin Tuck Against Resistance', ['ball'], 'neck_flexion', 'isolation', 'beginner',
      [('hyoid', P), ('deep_neck_flexors', S)],
      ['Sit tall with a small ball between the chin and the top of the breastbone', 'Tuck the chin down to squeeze the ball',
       'Hold, or do slow squeezes'],
      'Squeezing a ball under the chin works the muscles under the jaw harder than lifting your head while lying down, and feels easier.',
      aliases=['CTAR'], studies=['yoon-2014']),
    E('inspiratory-muscle-training', 'Inspiratory Muscle Training', ['breathing_trainer'], 'breathing', 'isolation', 'beginner',
      [('diaphragm', P), ('neck_flexors', S)],
      ['Nose clip on, lips sealed around the trainer', 'Breathe in hard and fast against the load, filling the lower ribs',
       'Breathe out slowly; about 30 breaths a session'],
      'Breathing in against a loaded valve. Eight weeks at a high load thickened the diaphragm and raised inspiratory '
      'strength in healthy adults; in athletes it improved time trials and endurance.',
      aliases=['IMT', 'respiratory muscle training'], studies=['enright-2006', 'hajghanbari-2013']),
    E('expiratory-muscle-training', 'Expiratory Muscle Training', ['breathing_trainer'], 'breathing', 'isolation', 'beginner',
      [('breathing_out', P), ('rectus_abdominis', S), ('obliques', S), ('transversus', S)],
      ['Breathe in fully, then seal the lips around the trainer', 'Blow out hard until the valve opens and keep blowing',
       'Work for 10 to 15 minutes at a moderate load'],
      'Breathing out hard against a valve works the abdominal wall and the muscles that pull the ribs down. Four weeks '
      'made the neck and abdominal muscles more resistant to fatigue under a breathing load.',
      aliases=['EMT', 'EMST'], studies=['tsukamoto-2024']),
]

# ------------------------------------------------------------------ studies
STUDIES = [
    dict(id='gordon-2004', authors='Gordon KD, Pardo RD, Johnson JA, King GJ, Miller TA', year=2004,
         title='Electromyographic activity and strength during maximum isometric pronation and supination efforts in healthy adults',
         journal='Journal of Orthopaedic Research', design='Fine-wire EMG + torque, 14 adults, 5 forearm positions',
         finding='Pronator teres and both heads of pronator quadratus drove pronation; supinator and biceps drove supination. '
                 'Supination was strongest from a pronated start, pronation from a supinated one.'),
    dict(id='basmajian-travill-1961', authors='Basmajian JV, Travill A', year=1961,
         title='Electromyography of the pronator muscles in the forearm',
         journal='The Anatomical Record', design='Intramuscular EMG, healthy adults',
         finding='Pronator quadratus works in every pronation; pronator teres joins when the turn is fast or resisted.'),
    dict(id='travill-basmajian-1961', authors='Travill A, Basmajian JV', year=1961,
         title='Electromyography of the supinators of the forearm',
         journal='The Anatomical Record', design='Intramuscular EMG, healthy adults',
         finding='The supinator turns the palm up alone in slow, unloaded supination; the biceps joins against resistance.'),
    dict(id='cooney-1985', authors='Cooney WP, An KN, Daube JR, Askew LJ', year=1985,
         title='Electromyographic analysis of the thumb: a study of isometric forces in pinch and grasp',
         journal='The Journal of Hand Surgery', design='Integrated EMG of the thumb muscles, 8 subjects',
         finding='Adductor pollicis and flexor pollicis longus shared pinch and grasp; abductor pollicis brevis and opponens '
                 'led abduction; EPL and APL led extension; the first dorsal interosseous helped in pinch.'),
    dict(id='date-2024', authors='Date S, Kurumadani H, Kurauchi K, Fukushima T, Goto N, Sunagawa T', year=2024,
         title='Effect of extension of the ulnar fingers on force control and muscle activity of the hand during a precision pinch',
         journal='The Journal of Hand Surgery, European Volume', design='Surface EMG of 9 hand muscles, 27 adults',
         finding='With the ring and little fingers straight, flexor pollicis brevis, the first lumbrical and the finger '
                 'extensors worked harder and pinch force came about 20% faster.'),
    dict(id='hagg-1997', authors='Hägg GM, Milerad E', year=1997,
         title='Forearm extensor and flexor muscle exertion during simulated gripping work -- an electromyographic study',
         journal='Clinical Biomechanics', design='EMG fatigue during intermittent gripping, 9 women',
         finding='The wrist and finger extensors fatigued during gripping at every work-rest regime, more than the flexors.'),
    dict(id='van-elk-2004', authors='van Elk N, Faes M, Degens H, Kooloos JG, de Lint JA, Hopman MT', year=2004,
         title='The application of an external wrist extension force reduces electromyographic activity of wrist extensor muscles during gripping',
         journal='Journal of Orthopaedic and Sports Physical Therapy', design='Surface EMG, gripping at 10–30% MVC',
         finding='Extensor carpi radialis brevis and extensor digitorum worked in every grip; supporting the wrist cut their activity.'),
    dict(id='saeterbakken-2013', authors='Saeterbakken AH, Fimland MS', year=2013,
         title='Effects of body position and loading modality on muscle activity and strength in shoulder presses',
         journal='Journal of Strength and Conditioning Research', design='Crossover EMG + 1RM, 15 trained men',
         finding='Dumbbells raised front-delt EMG versus the barbell; the standing barbell press raised triceps EMG.'),
    dict(id='coratella-2022', authors='Coratella G, Tornatore G, Longo S, et al.', year=2022,
         title='Front vs back and barbell vs machine overhead press: an electromyographic analysis and implications for resistance training',
         journal='Frontiers in Physiology', design='EMG, competitive bodybuilders',
         finding='Free-barbell presses excited the deltoids more than a machine; behind-the-neck shifted work to the side and rear delts.'),
    dict(id='lauver-2016', authors='Lauver JD, Cayot TE, Scheuermann BW', year=2016,
         title='Influence of bench angle on upper extremity muscular activation during bench press exercise',
         journal='European Journal of Sport Science', design='EMG across bench angles',
         finding='Moderate inclines increased clavicular-head activity; steeper inclines raised anterior-deltoid involvement.'),
    dict(id='rodriguez-ridao-2020', authors='Rodríguez-Ridao D, Antequera-Vique JA, Martín-Fuentes I, Muyor JM', year=2020,
         title='Effect of Five Bench Inclinations on the Electromyographic Activity of the Pectoralis Major, Anterior Deltoid, and Triceps Brachii during the Bench Press Exercise',
         journal='International Journal of Environmental Research and Public Health', design='EMG at 0–60° inclines',
         finding='Around 30° maximised upper-chest activity; higher angles shifted work to the front delt.'),
    dict(id='caterisano-2002', authors='Caterisano A, Moss RF, Pellinger TK, et al.', year=2002,
         title='The effect of back squat depth on the EMG activity of 4 superficial hip and thigh muscles',
         journal='Journal of Strength and Conditioning Research', design='EMG at partial, parallel and full depth',
         finding='Gluteus maximus contributed more as squat depth increased.'),
    dict(id='contreras-2015', authors='Contreras B, Vigotsky AD, Schoenfeld BJ, Beardsley C, Cronin J', year=2015,
         title='A Comparison of Gluteus Maximus, Biceps Femoris, and Vastus Lateralis Electromyographic Activity in the Back Squat and Barbell Hip Thrust Exercises',
         journal='Journal of Applied Biomechanics', design='EMG, trained women',
         finding='The hip thrust produced higher glute max and biceps femoris EMG than the back squat.'),
    dict(id='plotkin-2023', authors='Plotkin DL, Rodas MA, Vigotsky AD, et al.', year=2023,
         title='Hip thrust and back squat training elicit similar gluteus muscle hypertrophy and transfer similarly to the deadlift',
         journal='Frontiers in Physiology', design='9-week randomised training study',
         finding='Despite higher hip-thrust EMG, glute growth was similar; squats grew the quads and adductors more.'),
    dict(id='maeo-2021', authors='Maeo S, Huang M, Wu Y, et al.', year=2021,
         title='Greater Hamstrings Muscle Hypertrophy but Similar Damage Protection after Training at Long versus Short Muscle Lengths',
         journal='Medicine & Science in Sports & Exercise', design='12-week within-subject trial',
         finding='Seated leg curls (hamstrings long) produced more hamstring growth than lying leg curls.'),
    dict(id='maeo-2023', authors='Maeo S, Wu Y, Huang M, et al.', year=2023,
         title='Triceps brachii hypertrophy is substantially greater after elbow extension training performed in the overhead versus neutral arm position',
         journal='European Journal of Sport Science', design='12-week within-subject trial',
         finding='Overhead extensions grew the triceps, especially the long head, more than pushdowns.'),
    dict(id='youdas-2010', authors='Youdas JW, Amundson CL, Cicero KS, et al.', year=2010,
         title='Surface electromyographic activation patterns and elbow joint motion during a pull-up, chin-up, or perfect-pullup rotational exercise',
         journal='Journal of Strength and Conditioning Research', design='EMG across pull-up variants',
         finding='Lats were highly active in all variants; the chin-up recruited the biceps more.'),
    dict(id='andersen-2014', authors='Andersen V, Fimland MS, Wiik E, Skoglund A, Saeterbakken AH', year=2014,
         title='Effects of grip width on muscle strength and activation in the lat pull-down',
         journal='Journal of Strength and Conditioning Research', design='EMG + strength across grip widths',
         finding='Grip width changed lat activation only modestly; medium and wide grips were similar.'),
    dict(id='schoenfeld-2017', authors='Schoenfeld BJ, Ogborn D, Krieger JW', year=2017,
         title='Dose-response relationship between weekly resistance training volume and increases in muscle mass: A systematic review and meta-analysis',
         journal='Journal of Sports Sciences', design='Meta-analysis',
         finding='More weekly sets were associated with more growth; 10+ sets per muscle per week outperformed lower volumes.'),
    dict(id='distefano-2009', authors='Distefano LJ, Blackburn JT, Marshall SW, Padua DA', year=2009,
         title='Gluteal muscle activation during common therapeutic exercises',
         journal='Journal of Orthopaedic & Sports Physical Therapy', design='Surface EMG, 21 active adults, 12 exercises',
         finding='Side-lying hip abduction gave the highest glute medius activity (81% MVIC); single-leg squats and deadlifts gave the highest glute max activity (59% MVIC).'),
    dict(id='boren-2011', authors='Boren K, Conrey C, Le Coguic J, Paprocki L, Voight M, Robinson TK', year=2011,
         title='Electromyographic analysis of gluteus medius and gluteus maximus during rehabilitation exercises',
         journal='International Journal of Sports Physical Therapy', design='Surface EMG, 24 healthy adults, 18 exercises',
         finding='Side-plank hip abduction produced the highest glute medius activity (103% MVIC); front plank with hip extension led for glute max (106% MVIC).'),
    dict(id='selkowitz-2013', authors='Selkowitz DM, Beneck GJ, Powers CM', year=2013,
         title='Which exercises target the gluteal muscles while minimizing activation of the tensor fascia lata? Electromyographic assessment using fine-wire electrodes',
         journal='Journal of Orthopaedic & Sports Physical Therapy', design='Fine-wire EMG, 20 healthy adults, 11 exercises',
         finding='The clam, side step, single-leg bridge and quadruped hip extension worked glute medius and upper glute max while keeping the TFL quiet.'),
    dict(id='moore-2020', authors='Moore D, Semciw AI, Pizzari T', year=2020,
         title='A systematic review and meta-analysis of common therapeutic exercises that generate highest muscle activity in the gluteus medius and gluteus minimus segments',
         journal='International Journal of Sports Physical Therapy', design='Systematic review and meta-analysis, 56 studies',
         finding='Hip hitch / pelvic drop variations reached high activity in every glute medius and minimus segment; standing hip abduction and side-lying abduction also targeted glute minimus.'),
    dict(id='kim-2026', authors='Kim S, Burland JP, Morgan KD, DiStefano LJ, Boling MC, Glaviano NR', year=2026,
         title='Superficial and Deep Gluteal Muscle Activation During Common Therapeutic Exercises: A Muscle Functional Magnetic Resonance Imaging Analysis',
         journal='Sports Health', design='Muscle-functional MRI, 10 active adults, 4 exercises',
         finding='Side-lying abduction with external rotation activated TFL, glute minimus and piriformis most; the clamshell gave the largest obturator internus response.'),
    dict(id='hodges-2014', authors='Hodges PW, McLean L, Hodder J', year=2014,
         title='Insight into the function of the obturator internus muscle in humans: observations with development and validation of an electromyography recording technique',
         journal='Journal of Electromyography and Kinesiology', design='Fine-wire EMG, 10 adults',
         finding='Obturator internus was most active in hip extension, then external rotation, then abduction, and often switched on first.'),
    dict(id='andersson-1997', authors='Andersson EA, Nilsson J, Ma Z, Thorstensson A', year=1997,
         title='Abdominal and hip flexor muscle activation during various training exercises',
         journal='European Journal of Applied Physiology', design='Surface and fine-wire EMG, 6 men, 38 exercises',
         finding='Hip flexors worked hard only when the hip flexed; leg lifts activated the iliacus and sartorius more than hip-flexion sit-ups.'),
    dict(id='serner-2014', authors='Serner A, Jakobsen MD, Andersen LL, Hölmich P, Sundstrup E, Thorborg K', year=2014,
         title='EMG evaluation of hip adduction exercises for soccer players: implications for exercise selection in prevention and treatment of groin injuries',
         journal='British Journal of Sports Medicine', design='Surface EMG, 40 elite soccer players, 8 exercises',
         finding='Adductor longus activity ranged from 14% to 108% MVC; the Copenhagen adduction and elastic-band adduction were the high-intensity dynamic options.'),
    dict(id='haroy-2019', authors='Harøy J, Clarsen B, Wiger EG, et al.', year=2019,
         title='The Adductor Strengthening Programme prevents groin problems among male football players: a cluster-randomised controlled trial',
         journal='British Journal of Sports Medicine', design='Cluster-randomised trial, 652 players in 35 teams',
         finding='A programme built on the Copenhagen adduction lowered the risk of groin problems by 41% over a season.'),
    dict(id='bourne-2017', authors='Bourne MN, Williams MD, Opar DA, et al.', year=2017,
         title='Impact of exercise selection on hamstring muscle activation',
         journal='British Journal of Sports Medicine', design='EMG + functional MRI, 24 recreationally active men',
         finding='45° hip extension selectively worked the long hamstrings; the Nordic curl preferentially recruited the semitendinosus.'),
    dict(id='kulig-2004', authors='Kulig K, Burnfield JM, Requejo SM, Sperry M, Terk M', year=2004,
         title='Selective activation of tibialis posterior: evaluation by magnetic resonance imaging',
         journal='Medicine & Science in Sports & Exercise', design='Muscle MRI, 5 healthy adults, 3 exercises',
         finding='Resisted foot adduction activated tibialis posterior selectively (+50%, others under 5%); the heel raise worked it less than the gastrocnemius, fibularis longus and soleus.'),
    dict(id='mendez-rebolledo-2026', authors='Mendez-Rebolledo G, López-Ramírez R, Rondón-Pérez N, Martinez-Valdes E, Guzmán-Venegas R', year=2026,
         title='Therapeutic Exercises Induce Distinct Regional Activation Patterns of the Fibularis Longus Muscle in People With Chronic Ankle Instability',
         journal='Sports Health', design='High-density EMG, 40 active adults (20 with ankle instability)',
         finding='Band-resisted eversion worked the posterior part of fibularis longus most; balance-board tasks shifted activity forward.'),
    dict(id='gooding-2016', authors='Gooding TM, Feger MA, Hart JM, Hertel J', year=2016,
         title='Intrinsic Foot Muscle Activation During Specific Exercises: A T2 Time Magnetic Resonance Imaging Study',
         journal='Journal of Athletic Training', design='T2 MRI, 8 collegiate runners, 4 exercises',
         finding='The short foot and toe spread-out raised activation in every plantar intrinsic muscle the most (up to 35%); toe-extension drills less.'),
    dict(id='mulligan-2013', authors='Mulligan EP, Cook PG', year=2013,
         title='Effect of plantar intrinsic muscle training on medial longitudinal arch morphology and dynamic function',
         journal='Manual Therapy', design='Single-group training study, 21 adults (42 feet), 4 weeks',
         finding='Short-foot training reduced navicular drop by about 2 mm, raised the arch slightly and improved balance-and-reach performance.'),
    dict(id='dumoulin-2018', authors='Dumoulin C, Cacciari LP, Hay-Smith EJC', year=2018,
         title='Pelvic floor muscle training versus no treatment, or inactive control treatments, for urinary incontinence in women',
         journal='Cochrane Database of Systematic Reviews', design='Systematic review, 31 trials, 1817 women',
         finding='Women with stress incontinence who trained the pelvic floor were about eight times more likely to report cure (56% vs 6%).'),
    dict(id='castelein-2016', authors='Castelein B, Cagnie B, Parlevliet T, Cools A', year=2016,
         title='Serratus anterior or pectoralis minor: Which muscle has the upper hand during protraction exercises?',
         journal='Manual Therapy', design='Controlled laboratory EMG study, 26 adults; fine-wire electrodes in the pectoralis minor',
         finding='The pec minor worked at 15–29% MVIC and the serratus anterior at 15–43%; the serratus punch favoured the serratus most.'),
    dict(id='ekstrom-2008', authors='Ekstrom RA, Osborn RW, Hauer PL', year=2008,
         title='Surface electromyographic analysis of the low back muscles during rehabilitation exercises',
         journal="Journal of Orthopaedic & Sports Physical Therapy", design='Surface EMG, three groups of about 30 adults aged 21–35',
         finding='Prone back extension against resistance drove the multifidus and longissimus above 90% MVIC; bridges, side bridges and arm and leg raises stayed under 50%.'),
    dict(id='falla-2003', authors="Falla D, Jull G, Dall'Alba P, Rainoldi A, Merletti R", year=2003,
         title='An electromyographic analysis of the deep cervical flexor muscles in performance of craniocervical flexion',
         journal='Physical Therapy', design='EMG from electrodes on the back of the throat, 10 healthy adults',
         finding='Deep neck flexor activity rose in a straight line with each of the five stages of the chin-nod test.'),
    dict(id='yoon-2014', authors='Yoon WL, Khoo JK, Rickard Liow SJ', year=2014,
         title='Chin tuck against resistance (CTAR): new method for enhancing suprahyoid muscle activity using a Shaker-type exercise',
         journal='Dysphagia', design='Crossover surface EMG, 40 healthy adults',
         finding='Squeezing a ball under the chin gave higher peak suprahyoid EMG than the lying head lift (Shaker), and felt less strenuous.'),
    dict(id='enright-2006', authors='Enright SJ, Unnithan VB, Heward C, Withnall L, Davies DH', year=2006,
         title='Effect of high-intensity inspiratory muscle training on lung volumes, diaphragm thickness, and exercise capacity in subjects who are healthy',
         journal='Physical Therapy', design='Randomised controlled trial, 20 healthy adults, 8 weeks at 80% of maximal effort',
         finding='Training thickened the contracted diaphragm and raised inspiratory pressure, lung volumes and exercise capacity; controls did not change.'),
    dict(id='hajghanbari-2013', authors='HajGhanbari B, Yamabayashi C, Buna TR, et al.', year=2013,
         title='Effects of respiratory muscle training on performance in athletes: a systematic review with meta-analyses',
         journal='Journal of Strength and Conditioning Research', design='Systematic review and meta-analysis, 21 randomised trials in athletes',
         finding='Respiratory muscle training improved time trials, endurance time and Yo-Yo test repetitions, and mostly raised inspiratory muscle strength and endurance.'),
    dict(id='tsukamoto-2024', authors='Tsukamoto T, Maruyama H', year=2024,
         title='Effect of expiratory muscle training on respiratory muscle fatigue in healthy adults: a randomized controlled trial',
         journal='Journal of Physical Therapy Science', design='Randomised controlled trial, 31 healthy men, 4 weeks at 50% of maximal expiratory pressure',
         finding='After training, the sternocleidomastoid, rectus abdominis and obliques no longer showed EMG signs of fatigue under an inspiratory load.'),
    dict(id='pedrosa-2022', authors='Pedrosa GF, Lima FV, Schoenfeld BJ, et al.', year=2022,
         title='Partial range of motion training elicits favorable improvements in muscular adaptations when carried out at long muscle lengths',
         journal='European Journal of Sport Science', design='Training study, knee extension',
         finding='Partial reps at long quad lengths grew the quads as well as or better than full reps.'),
]

# ------------------------------------------------------------------ labs
def LAB(id, axis, unit, x, phases, series, share, share_conf, grade, studies, summary, method='synthesised', confidence='moderate'):
    return dict(id=id, axisLabel=axis, unit=unit,
                phases=[dict(id=p[0], name=p[1], start=p[2], end=p[3], focus=p[4], caption=p[5],
                             notes=[dict(target=t, text=txt) for t, txt in p[6]]) for p in phases],
                activation=dict(x=x, series=[dict(target=t, values=v) for t, v in series], method=method, confidence=confidence),
                share=[dict(target=t, low=a, high=b) for t, a, b in share], shareConfidence=share_conf,
                evidence=dict(grade=grade, studies=studies, summary=summary))

LABS = [
    LAB('overhead-press', 'Shoulder elevation', '°', [0, 30, 60, 90, 120, 150, 180],
        [('start', 'Start', 0, 30, 15, 'Bar at the chin',
          [('delt_front', 'initiates the press through shoulder flexion.'), ('pec_upper', 'assists the first degrees of flexion.'),
           ('delt_side', 'is barely involved yet.'), ('triceps_short', 'are quiet; the elbow is still bent.')]),
         ('press', 'Press', 30, 120, 75, 'Passing the forehead',
          [('delt_front', 'hits its peak drive.'), ('delt_side', 'climbs fast as the arm rises.'),
           ('triceps_short', 'start extending the elbow.'), ('pec_upper', 'gives a moderate assist.')]),
         ('lockout', 'Lockout', 120, 180, 150, 'Biceps by the ears',
          [('delt_side', 'finishes elevation and holds the bar.'), ('triceps_short', 'lock out the elbows.'),
           ('delt_front', 'stays on to stabilise overhead.'), ('serratus', 'and the traps rotate the shoulder blades upward.')])],
        [('delt_front', [32, 70, 86, 85, 78, 70, 63]), ('delt_side', [10, 18, 35, 55, 70, 78, 79]),
         ('triceps_short', [8, 15, 25, 33, 45, 56, 62]), ('pec_upper', [22, 20, 18, 17, 16, 17, 18]),
         ('traps_upper', [9, 12, 14, 17, 21, 25, 30]), ('serratus', [8, 10, 13, 16, 21, 26, 31]), ('delt_rear', [12, 13, 14, 14, 14, 14, 13])],
        [('delt_front', 40, 50), ('delt_side', 30, 40), ('triceps_short', 10, 20), ('pec_upper', 5, 10), ('traps_upper', 3, 6), ('serratus', 2, 5), ('delt_rear', 0, 5)],
        'low', 'B', ['saeterbakken-2013', 'coratella-2022'],
        'Deltoid EMG is high throughout the press. Dumbbells raise front-delt activity, the standing barbell raises triceps activity, and pressing behind the neck shifts work to the side and rear delts.'),
    LAB('bench-press', 'Rep progress', '%', [0, 20, 40, 60, 80, 100],
        [('bottom', 'Bottom', 0, 25, 10, 'Bar on the chest',
          [('pec_mid', 'is stretched and drives the first push.'), ('delt_front', 'helps move the arm forward.'), ('triceps_short', 'are still low.')]),
         ('drive', 'Drive', 25, 70, 45, 'Mid-press',
          [('pec_mid', 'stays near its peak.'), ('triceps_short', 'ramp up as the elbows open.'), ('pec_upper', 'assists, more with an incline.')]),
         ('lockout', 'Lockout', 70, 100, 88, 'Arms straight',
          [('triceps_short', 'peak to lock the elbows.'), ('serratus', 'protracts the shoulder blades a little.'), ('pec_mid', 'tapers off.')])],
        [('pec_mid', [80, 88, 82, 70, 55, 40]), ('pec_upper', [50, 55, 52, 45, 38, 30]), ('delt_front', [55, 62, 60, 55, 48, 40]),
         ('triceps_short', [30, 40, 55, 70, 82, 85]), ('triceps_long', [20, 28, 38, 48, 55, 58]), ('serratus', [15, 18, 22, 26, 32, 38])],
        [('pec_mid', 35, 45), ('delt_front', 15, 25), ('triceps_short', 15, 25), ('pec_upper', 10, 15), ('triceps_long', 5, 10)],
        'low', 'B', ['lauver-2016', 'rodriguez-ridao-2020'],
        'Flat pressing drives the sternocostal chest hardest. Around 30° of incline shifts activity toward the upper chest; steeper inclines hand more of the lift to the front delt.'),
    LAB('back-squat', 'Rep progress (hole → standing)', '%', [0, 20, 40, 60, 80, 100],
        [('hole', 'Hole', 0, 30, 10, 'Deepest point',
          [('vasti', 'are at their longest and working hard.'), ('glute_max', 'and adductor magnus drive the hips out of the hole.'), ('erectors', 'hold the torso angle.')]),
         ('drive', 'Drive', 30, 70, 50, 'Through the sticking point',
          [('vasti', 'carry most of the load.'), ('glute_max', 'keeps extending the hip.'), ('adductors', 'taper as the hip opens.')]),
         ('lockout', 'Lockout', 70, 100, 90, 'Standing tall',
          [('glute_max', 'finishes hip extension.'), ('vasti', 'drop off as the knee straightens.')])],
        [('vasti', [85, 90, 82, 68, 50, 30]), ('glute_max', [60, 65, 55, 45, 38, 30]), ('adductors', [55, 58, 50, 40, 30, 20]),
         ('rectus_femoris', [45, 50, 48, 42, 35, 25]), ('erectors', [50, 52, 50, 45, 40, 35]), ('hamstrings', [20, 25, 28, 26, 22, 15])],
        [('vasti', 35, 45), ('glute_max', 20, 30), ('adductors', 15, 25), ('rectus_femoris', 5, 10), ('erectors', 5, 10)],
        'low', 'B', ['caterisano-2002', 'plotkin-2023', 'contreras-2015'],
        'Deeper squats raise glute max involvement. Over 9 weeks, squats and hip thrusts grew the glutes similarly, while squats grew the quads and adductors more.'),
    LAB('romanian-deadlift', 'Rep progress (stretch → standing)', '%', [0, 20, 40, 60, 80, 100],
        [('stretch', 'Stretch', 0, 30, 10, 'Bar below the knees',
          [('hamstrings', 'are at their longest and most loaded.'), ('erectors', 'hold the spine neutral.'), ('adductors', 'help start hip extension.')]),
         ('drive', 'Drive', 30, 75, 55, 'Hips moving forward',
          [('glute_max', 'take over as the hip opens.'), ('hamstrings', 'keep pulling the pelvis back.')]),
         ('lockout', 'Lockout', 75, 100, 90, 'Standing',
          [('glute_max', 'finishes hip extension.'), ('forearm_flexors', 'still hold the bar.')])],
        [('hamstrings', [78, 85, 80, 65, 48, 30]), ('glute_max', [45, 60, 72, 75, 65, 50]), ('erectors', [70, 72, 70, 65, 55, 40]),
         ('adductors', [50, 52, 45, 35, 25, 15]), ('forearm_flexors', [60, 60, 60, 58, 58, 56]), ('traps_upper', [28, 30, 30, 32, 34, 36])],
        [('hamstrings', 35, 45), ('glute_max', 25, 35), ('erectors', 15, 20), ('adductors', 5, 10)],
        'low', 'C', ['maeo-2021'],
        'Direct EMG data for the RDL is thin, so this curve is built from hinge biomechanics. The key training finding: hamstrings loaded at long lengths (as here) grew more than when trained short.',
        confidence='low'),
    LAB('pull-up', 'Rep progress (hang → chin over bar)', '%', [0, 20, 40, 60, 80, 100],
        [('hang', 'Hang', 0, 25, 8, 'Dead hang',
          [('traps_lower', 'pull the shoulder blades down first.'), ('lats', 'start the pull from full stretch.')]),
         ('pull', 'Pull', 25, 75, 50, 'Elbows driving down',
          [('lats', 'reach peak drive.'), ('teres_major', 'works with the lats.'), ('biceps', 'ramp up as the elbows bend.')]),
         ('top', 'Top', 75, 100, 90, 'Chin over the bar',
          [('biceps', 'and brachialis finish the elbow bend.'), ('rhomboids', 'squeeze the shoulder blades together.')])],
        [('lats', [55, 75, 85, 80, 70, 60]), ('teres_major', [45, 60, 68, 64, 55, 48]), ('biceps', [25, 40, 55, 68, 75, 78]),
         ('brachialis', [30, 45, 58, 65, 70, 72]), ('traps_lower', [50, 55, 50, 45, 42, 40]), ('rhomboids', [30, 40, 50, 58, 65, 70])],
        [('lats', 35, 45), ('biceps', 12, 18), ('teres_major', 8, 12), ('brachialis', 8, 12), ('rhomboids', 5, 10), ('traps_lower', 5, 10)],
        'low', 'B', ['youdas-2010', 'andersen-2014'],
        'The lats are highly active in every pull-up variant; a supinated (chin-up) grip adds biceps. Grip width changes lat activation only modestly.'),
    LAB('hip-thrust', 'Rep progress (bottom → lockout)', '%', [0, 20, 40, 60, 80, 100],
        [('bottom', 'Bottom', 0, 30, 10, 'Hips down',
          [('vasti', 'hold the knee angle.'), ('glute_max', 'starts the drive.')]),
         ('drive', 'Drive', 30, 70, 50, 'Hips rising',
          [('glute_max', 'climbs steeply.'), ('glute_med', 'keeps the knees from caving.')]),
         ('lockout', 'Lockout', 70, 100, 92, 'Full hip extension',
          [('glute_max', 'peaks, short and fully contracted.'), ('hamstrings', 'assist hip extension.')])],
        [('glute_max', [35, 50, 65, 80, 92, 95]), ('hamstrings', [25, 30, 35, 38, 40, 40]), ('vasti', [40, 42, 40, 35, 30, 28]),
         ('glute_med', [25, 30, 38, 45, 50, 52]), ('adductors', [25, 28, 30, 30, 28, 25]), ('erectors', [30, 32, 35, 38, 40, 40])],
        [('glute_max', 50, 60), ('hamstrings', 10, 15), ('vasti', 10, 15), ('glute_med', 5, 10), ('adductors', 5, 10)],
        'low', 'B', ['contreras-2015', 'plotkin-2023'],
        'Hip thrusts show higher glute EMG than squats, yet over 9 weeks both grew the glutes similarly. High activation alone does not guarantee more growth.'),
    LAB('lateral-raise', 'Shoulder abduction', '°', [0, 20, 40, 60, 80, 100],
        [('bottom', 'Bottom', 0, 30, 10, 'Arms at the sides',
          [('rotator_cuff', 'supraspinatus starts the motion.'), ('delt_side', 'takes over quickly.')]),
         ('mid', 'Mid', 30, 70, 50, 'Halfway up',
          [('delt_side', 'climbs toward its peak.'), ('delt_front', 'assists, more with a forward arc.')]),
         ('top', 'Top', 70, 100, 90, 'Shoulder height',
          [('delt_side', 'peaks.'), ('traps_upper', 'and serratus rotate the shoulder blade for the last degrees.')])],
        [('delt_side', [30, 50, 70, 85, 92, 95]), ('delt_front', [20, 28, 35, 40, 42, 45]), ('delt_rear', [15, 20, 25, 30, 32, 34]),
         ('traps_upper', [10, 18, 28, 40, 55, 65]), ('serratus', [10, 15, 22, 30, 38, 45]), ('rotator_cuff', [40, 45, 45, 42, 40, 38])],
        [('delt_side', 45, 55), ('traps_upper', 10, 20), ('delt_front', 10, 15), ('rotator_cuff', 10, 15), ('serratus', 5, 10), ('delt_rear', 5, 8)],
        'low', 'C', [],
        'Built from shoulder-abduction mechanics: the side delt dominates, and upper traps and serratus rise near the top as the shoulder blade rotates. No single trial isolates this curve.',
        confidence='low'),
]


# ------------------------------------------------------------------ research (tools/content/research)
# One file per exercise, written from verified papers: range of motion, phases, per-muscle activation by phase
# (measured %MVIC where a study gives it, expert where it does not), the sticking point, takeaways, variations and
# the gaps in the evidence. studies.json holds every paper with its PMID/DOI, checked on Europe PMC.
RESEARCH = os.path.join(ROOT, 'tools', 'content', 'research')
CITE = re.compile(r'\s*\[([a-z][a-z0-9\-]*(?:\s*[,;]\s*[a-z][a-z0-9\-]*)*)\]')


def cited(text):
    """'Lats exceed ... [youdas-2010].' -> ('Lats exceed ....', ['youdas-2010'])"""
    ids = [i.strip() for g in CITE.findall(text or '') for i in re.split(r'[,;]', g)]
    return CITE.sub('', text or '').strip(), ids


def app_text(o):
    """The research files sometimes compare a value with the infographic the research started from, or with
    the app's labs as they were before this data replaced them; the app shows the studies only, so those
    clauses are dropped."""
    if isinstance(o, dict):
        return {k: app_text(v) for k, v in o.items()}
    if isinstance(o, list):
        return [app_text(v) for v in o]
    if not isinstance(o, str) or not re.search(r"infographic|\bthe app\b|\bapp's\b", o, re.I):
        return o
    o = re.sub(r',? so the infographic .*?(?=\.(?:\s|$))', '', o)
    o = re.sub(r"\s*\(the app's [^)]*\)", '', o)
    o = re.sub(r", so the app's share bars are unsupported", ', so no share percentages are given', o)
    o = re.sub(r";\s*the app's .*?(?=\.(?:\s|$))", '', o)
    o = ' '.join(s for s in re.split(r'(?<=\.)\s+(?=[A-Z])', o) if not re.search(r"\bthe app\b|\bapp's\b", s, re.I))
    parts = [p for p in re.split(r'(?<=[.;])\s+', o) if 'infographic' not in p.lower()]
    out = ' '.join(parts).strip()
    return out[:1].upper() + out[1:]


def ids(source):
    """'saeterbakken-2021; larsen-2020' -> ['saeterbakken-2021', 'larsen-2020']"""
    return [i.strip() for i in re.split(r'[,;]', source or '') if i.strip()]


def level(v):
    if not v:
        return None
    return dict(level=v.get('level'), value=v.get('value'), unit=v.get('unit'), evidence=v.get('evidence') or 'none',
                studies=ids(v.get('source')), note=v.get('note'))


NAMES = json.load(open(os.path.join(ROOT, 'tools', 'content', 'muscle_names.json')))
PHASE_PLAIN = {'Lockout': 'Top', 'Lockout (top)': 'Top', 'Near lockout': 'Near the top'}
PLAIN_MISSING = []                        # research files without a "plain" block: left out of the app until they have one


def plain_level(v):
    """A level as the app shows it: no study notes, the unit in plain words."""
    if not v:
        return None
    return dict({k: v[k] for k in ('level', 'value', 'evidence', 'studies')}, phase=v.get('phase'),
                unit=NAMES['units'].get(v['unit'], v['unit']) if v.get('unit') else None)


# How a rep's phases sit in time, for the movement graphics (web/rep.js, BodyXCore/Rep.swift): 'positions' are places
# along the way (bottom, middle, top), 'directions' are the way out and the way back (lift, lower), 'hold' stays put.
REP_POSITIONS = {'bottom', 'mid', 'top', 'sticking', 'start', 'end', 'extended', 'curled', 'bent', 'straight', 'low', 'high',
                 'palm_down', 'palm_up', 'hold', 'plus'}


def rep_kind(phases):
    if len(phases) < 2:
        return 'hold'
    return 'positions' if any(p['id'] in REP_POSITIONS for p in phases) else 'directions'


# The phase where the lift is hardest, read from each file's sticking point ("where"). 'guess' marks the ones whose
# own text says no study has measured it (or gives a study of another lift).
HARDEST_PHASE = {
    'back-squat': ('mid', 'study'), 'barbell-bench-press': ('mid', 'study'), 'barbell-curl': ('mid', 'study'),
    'close-grip-bench-press': ('sticking', 'study'), 'deadlift': ('mid', 'study'), 'dumbbell-lateral-raise': ('top', 'study'),
    'front-raise': ('top', 'guess'), 'hammer-curl': ('mid', 'guess'), 'incline-dumbbell-curl': ('mid', 'guess'),
    'leg-press': ('bottom', 'study'), 'overhead-press': ('mid', 'study'), 'preacher-curl': ('bottom', 'study'),
    'romanian-deadlift': ('bottom', 'guess'), 'skull-crusher': ('bottom', 'guess'),
}
# the little moving figure of a joint's range (web/rep.js DIALS, BodyXCore/Rep.swift): which part swings, and the two
# ends of the swing in degrees from its rest position (0: a straight elbow, knee or hip, the arm hanging, the foot flat,
# the body upright, the forearm pointing forward). Positive bends the joint, raises the arm forward or out to the side,
# leans the body forward, lifts the toes, turns the arm out. The amount of movement is the same as in the study.
def rom_swing(d, r):
    j, m, a, b = r['joint'].lower(), r['motion'].lower(), r['from_deg'], r['to_deg']
    if 'shoulder' in j:
        if 'rotation' in m:
            return 'turn', [a, b]
        if 'abduction' in m:
            return 'side', [a, b]
        return 'shoulder', [-a, -b] if m.startswith('extension') else [a, b]          # extension: behind the body
    if 'ankle' in j:
        if a > 60:                                       # an angle between the shin and the foot (90: foot flat)
            return 'ankle', [a - 90, b - 90]
        return 'ankle', [-a, -b] if 'to plantarflexion' in m else [a, b]              # given as toes-down degrees
    if 'trunk' in j:
        return 'lean', [a, b]
    if 'hip' in j:                                       # a hinge folds the body over still legs
        return 'lean' if d['exercise_id'] in ('deadlift', 'romanian-deadlift') else 'hip', [a, b]
    for k in ('knee', 'elbow'):
        if k in j:
            return k, [a, b]
    return None


def plain_research(d, muscles, sp, takeaways):
    """The app's view of one research file: everyday names and text from its "plain" block (tools/content/research
    README: written for someone who has never been in a gym), the measured levels and the study ids."""
    pl = d.get('plain')
    if not pl:
        PLAIN_MISSING.append(d['exercise_id'])
        return None
    tname = {t['id']: t['name'] for t in TARGETS}
    rom = []
    for i, r in enumerate(d.get('rom') or []):
        q = (pl.get('rom') or [])[i] if i < len(pl.get('rom') or []) else None
        deg = ' (%d° to %d°)' % (r['from_deg'], r['to_deg']) if r.get('from_deg') is not None and r.get('to_deg') is not None else ''
        rom.append(dict(joint=(q or {}).get('joint') or r['joint'][:1].upper() + r['joint'][1:],
                        text=(q or {}).get('text') or r['motion'] + deg, studies=ids(r.get('source'))))
        # degrees only where the research gives both ends; measured: taken from a study, else the usual range
        if r.get('from_deg') is not None and r.get('to_deg') is not None:
            dial, swing = rom_swing(d, r)
            rom[-1].update(dial=dial, swing=[round(float(x), 1) for x in swing], measured=r.get('evidence') == 'measured')
    hardest = None
    if pl.get('hardest'):
        hardest = dict(text=pl['hardest']['text'], studies=pl['hardest'].get('studies') or (sp or {}).get('studies') or [])
    elif sp:
        hardest = dict(text='%s. %s' % (sp['where'].rstrip('.'), sp['why']), studies=sp['studies'])
    if hardest:
        phase, how = HARDEST_PHASE[d['exercise_id']]      # a new sticking point needs a line in the table above
        assert phase in [p['id'] for p in d['phases']], d['exercise_id']
        hardest.update(phase=phase, measured=how == 'study')
    findings = [dict(text=f['text'], studies=f.get('studies') or []) for f in pl.get('findings') or []] or takeaways
    tips = [dict(change=t['change'], effect=t['effect'], studies=t.get('studies') or []) for t in pl.get('tips') or []]
    if not pl.get('tips'):
        tips = [dict(change=v['change'][:1].upper() + v['change'][1:], effect=v['effect'], studies=ids(v.get('source')))
                for v in d.get('variations') or []]
    return app_text(dict(
        confidence=d.get('confidence') or 'low', summary=pl.get('summary'),
        rom=rom, rep=rep_kind(d['phases']),
        phases=[dict(id=p['id'], name=PHASE_PLAIN.get(n, n)) for p in d['phases'] for n in [(pl.get('phases') or {}).get(p['id']) or p['label']]],
        muscles=[dict(name=NAMES['research'].get(m['name'].lower()) or tname.get(m['target'], m['name']), anatomical=m['name'],
                      target=m['target'], role=m['role'], phases=[plain_level(x) for x in m['phases']],
                      overall=plain_level(m['overall'])) for m in muscles],
        hardest=hardest, findings=findings, tips=tips, evidence=pl.get('evidence') or d.get('gaps'),
        studies=d.get('studies') or []))


def load_research():
    """-> ({exercise id: research}, {study id: study dict in the app's shape})"""
    if not os.path.isdir(RESEARCH):
        return {}, {}
    raw = json.load(open(os.path.join(RESEARCH, 'studies.json')))
    per, finding, notes = {}, {}, {}
    for f in sorted(glob.glob(os.path.join(RESEARCH, 'exercises', '*.json'))):
        d = json.load(open(f))
        order = [p['id'] for p in d['phases']]
        takeaways = []
        for t in d.get('takeaways') or []:
            text, refs = cited(t)
            takeaways.append(dict(text=text, studies=refs))
            for i in refs:
                finding.setdefault(i, text)
        for v in d.get('variations') or []:
            for i in ids(v.get('source')):
                finding.setdefault(i, '%s: %s.' % (v['change'][:1].upper() + v['change'][1:], v['effect'].rstrip('.')))
        sp = d.get('sticking_point')
        if sp:
            where, r1 = cited(sp.get('where'))
            why, r2 = cited(sp.get('why'))
            sp = dict(where=where, why=why, studies=list(dict.fromkeys(ids(sp.get('source')) + r1 + r2)))
        muscles = []
        for m in sorted(d['muscles'], key=lambda m: m.get('rank') or 99):
            o = level(m.get('overall'))
            for i in (o['studies'] if o and o['value'] is not None and o['note'] else []):
                finding.setdefault(i, '%s: %s %s. %s' % (m['muscle'][:1].upper() + m['muscle'][1:], o['value'], o['unit'], o['note']))
            for k, v in list((m.get('by_phase') or {}).items()) + [('overall', m.get('overall'))]:
                for i in ids((v or {}).get('source')):
                    if v.get('note'):
                        notes.setdefault(i, '%s (%s): %s' % (m['muscle'][:1].upper() + m['muscle'][1:], k, v['note']))
            muscles.append(dict(name=m['muscle'], target=m['target'], role=m['role'], action=m.get('action'), how=m.get('how'),
                                phases=[dict(phase=k, **level(m['by_phase'][k])) for k in order if (m.get('by_phase') or {}).get(k)],
                                overall=o))
        for r in d.get('rom') or []:
            for i in ids(r.get('source')):
                if r.get('note'):
                    notes.setdefault(i, '%s %s: %s' % (r['joint'][:1].upper() + r['joint'][1:], r['motion'], r['note']))
        if sp:
            for i in sp['studies']:
                notes.setdefault(i, 'Sticking point: %s. %s' % (sp['where'], sp['why']))
        r = plain_research(d, muscles, sp, takeaways)
        if r:
            per[d['exercise_id']] = r
    studies = {}
    for k, v in raw.items():
        studies[k] = dict(id=k, authors=v['authors'], year=v['year'], title=v['title'].rstrip('.'), journal=v['journal'],
                          design=v.get('design') or v.get('method') or '',
                          finding=v.get('finding') or finding.get(k) or notes.get(k) or ('Method: %s.' % v['method'].rstrip('.') if v.get('method') else ''),
                          pmid=v.get('pmid'), doi=v.get('doi'))
    return per, studies


# ------------------------------------------------------------------ labs from the research
# A lab's curves are drawn from the research's per-phase levels (each phase's level at the lab phase's focus,
# straight lines between). Its notes are those levels, and its evidence is the studies' own numbers. The old
# share-of-work bars are gone: no study measured force shares for these lifts.
LEVEL = dict(minimal=12, low=35, moderate=62, high=92)
GRADE = dict(high='A', moderate='B', low='C')
WORKS = dict(minimal='barely works', low='works a little', moderate='works moderately', high='works hard')
AXIS_PLAIN = {'overhead-press': 'How high the arms are', 'bench-press': 'Through the rep',
              'back-squat': 'Through the rep, bottom to standing', 'romanian-deadlift': 'Through the rep, bottom to standing',
              'pull-up': 'Through the rep, hanging to chin over the bar', 'hip-thrust': 'Through the rep, bottom to top',
              'lateral-raise': 'How high the arms are'}
CAPTION_PLAIN = {'Through the sticking point': 'Through the hardest part', 'Full hip extension': 'Hips fully straight',
                 'Deepest point': 'At the bottom'}
LAB_EVIDENCE = {
    'overhead-press': (['campos-2020', 'hernandez-belmonte-2021', 'saeterbakken-2013', 'coratella-2022'],
        'The front and side of the shoulders do most of the work, the front a little more; the rear of the shoulder '
        'barely helps. The bar slows most around forehead height, as the shoulders tire before the triceps take over. '
        'No study has measured every muscle at every point of a heavy press.'),
    'bench-press': (['saeterbakken-2021', 'elliott-1989', 'larsen-2022', 'lauver-2016'],
        'With a heavy weight, the chest and the front of the shoulders work close to their limit from the start of the '
        'push to the top. The triceps work hard too, and take over more after the hardest part, a hand\'s width or so '
        'above the chest.'),
    'back-squat': (['park-2026', 'larsen-2021', 'kubo-2019'],
        'The quads do most of the work, far more than the glutes. Past the hardest part the quads ease off while the '
        'glutes and hamstrings work more. Deep squats still built more glute and inner-thigh muscle than half squats.'),
    'romanian-deadlift': (['lee-2018', 'mcallister-2014', 'martin-fuentes-2020'],
        'Mostly hamstrings and glutes: the front of the thigh does less than half of what it does in a normal deadlift. '
        'The hamstrings work about as hard as in any hamstring exercise, and the lower back less than they do.'),
    'pull-up': (['youdas-2010', 'dickie-2017'],
        'The lats work very hard, followed by the biceps. The muscles take turns: the lower traps and chest start the '
        'pull, and the biceps and lats finish it. Changing the grip changes the arms more than the back.'),
    'hip-thrust': (['contreras-2015', 'otsuka-2021', 'plotkin-2023'],
        'The glutes work about twice as hard as in a squat with a similar effort, and the quads work just as hard as in '
        'the squat. The hips are hardest to push at the bottom. Even so, 9 weeks of hip thrusts built no more glute '
        'muscle than squats did.'),
    'lateral-raise': (['campos-2020', 'reed-2013', 'coratella-2020b', 'wickham-2010'],
        'The side of the shoulder leads, with the rear of the shoulder helping a little more than the front. The rotator '
        'cuff does not start the lift on its own: it switches on together with the shoulder. Keeping the upper arm '
        'neutral gives the side of the shoulder the most work.'),
}


def first_sentence(text, cap=150):
    t = re.split(r'(?<=\.)\s+(?=[A-Z])', (text or '').strip())[0]
    return t if len(t) <= cap else t[:cap - 1].rsplit(' ', 1)[0] + '…'


def lab_from_research(lab, r):
    lp, rp = lab['phases'], r['phases']
    assert len(lp) == len(rp), lab['id']
    xs = lab['activation']['x']

    def at(m, k):
        lv = next((p for p in m['phases'] if p['phase'] == rp[k]['id']), None)
        return lv if lv and lv['level'] in LEVEL else None

    def interp(xv, pts):
        if xv <= pts[0][0]:
            return pts[0][1]
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            if xv <= x1:
                return round(y0 + (y1 - y0) * (xv - x0) / max(x1 - x0, 1e-9))
        return pts[-1][1]
    series, seen = [], set()
    for m in r['muscles']:
        pts = [(lp[k]['focus'], LEVEL[at(m, k)['level']]) for k in range(len(rp)) if at(m, k)]
        if len(pts) >= 2 and m['target'] not in seen:
            seen.add(m['target'])
            series.append(dict(target=m['target'], values=[interp(xv, pts) for xv in xs]))
    for k, p in enumerate(lp):
        notes, done = [], set()
        for m in sorted(r['muscles'], key=lambda m: -LEVEL[at(m, k)['level']] if at(m, k) else 0):
            lv = at(m, k)
            if not lv or m['target'] in done or len(notes) == 4:
                continue
            done.add(m['target'])
            text = '%s%s.' % (WORKS[lv['level']], ' (measured in studies)' if lv['evidence'] == 'measured' else '')
            notes.append(dict(target=m['target'], text=text))
        p['notes'] = notes
        p['name'] = rp[k]['name']
        p['caption'] = CAPTION_PLAIN.get(p['caption'], p['caption'])
    studies, summary = LAB_EVIDENCE[lab['id']]
    lab['activation'] = dict(x=xs, series=series[:7], confidence=r['confidence'],
                             method='drawn from the studies: measured where they measured it, otherwise estimated from how '
                                    'the exercise moves')
    lab['axisLabel'] = AXIS_PLAIN[lab['id']]
    lab['share'], lab['shareConfidence'] = [], 'none'
    lab['evidence'] = dict(grade=GRADE.get(r['confidence'], 'C'), studies=studies, summary=summary)


def merge_roles(e, r):
    """The research's role for every muscle it names; the app's other muscles stay; new ones are added."""
    order = {P: 0, S: 1, X: 2}
    res = {}
    for m in r['muscles']:
        if m['target'] not in res or order[m['role']] < order[res[m['target']]]:
            res[m['target']] = m['role']
    out = [dict(target=m['target'], role=res.pop(m['target'], m['role'])) for m in e['muscles']]
    return out + [dict(target=t, role=ro) for t, ro in res.items()]


def main():
    catalog_path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'Assets', 'Anatomy', 'catalog.json')
    tids = {t['id'] for t in TARGETS}
    research, rstudies = load_research()
    for st in STUDIES:                                   # the same paper: take its PMID/DOI
        r = rstudies.pop(st['id'], None)
        if r:
            st['pmid'], st['doi'] = r['pmid'], r['doi']
    STUDIES.extend(sorted(rstudies.values(), key=lambda st: st['id']))
    sids = {s['id'] for s in STUDIES}
    lids = {l['id'] for l in LABS}
    errors = []
    eids = {e['id'] for e in EXERCISES}
    labs = {l['id']: l for l in LABS}
    for e in EXERCISES:
        if e['id'] in research:
            e['research'] = research[e['id']]
            e['muscles'] = merge_roles(e, e['research'])
            if e['lab'] in labs:
                lab_from_research(labs[e['lab']], e['research'])
    for k, r in research.items():
        if k not in eids:
            errors.append(f'research for an exercise not in the library: {k}')
        refs = list(r['studies']) + [i for x in r['findings'] + r['tips'] + r['rom'] for i in x['studies']]
        refs += (r['hardest'] or {}).get('studies', [])
        for m in r['muscles']:
            if m['target'] not in tids:
                errors.append(f'{k}: research names an unknown target {m["target"]}')
            refs += [i for p in m['phases'] + ([m['overall']] if m['overall'] else []) for i in p['studies']]
        errors += [f'{k}: research cites an unknown study {i}' for i in sorted({i for i in refs if i and i not in sids})]
    for st in STUDIES:
        if not st['finding']:
            errors.append(f"study {st['id']} has no finding")
    for e in EXERCISES:
        for m in e['muscles']:
            if m['target'] not in tids:
                errors.append(f"{e['id']}: unknown target {m['target']}")
        if e['lab'] and e['lab'] not in lids:
            errors.append(f"{e['id']}: unknown lab {e['lab']}")
        for st in e['studies']:
            if st not in sids:
                errors.append(f"{e['id']}: unknown study {st}")
    ids = [e['id'] for e in EXERCISES]
    errors += [f'duplicate exercise {i}' for i in sorted({i for i in ids if ids.count(i) > 1})]
    for l in LABS:
        for s in l['evidence']['studies']:
            if s not in sids:
                errors.append(f"{l['id']}: unknown study {s}")
        for se in l['activation']['series']:
            if se['target'] not in tids:
                errors.append(f"{l['id']}: unknown series target {se['target']}")
            if len(se['values']) != len(l['activation']['x']):
                errors.append(f"{l['id']}: series length {se['target']}")
    if os.path.exists(catalog_path):
        bases = {s['base'] for s in json.load(open(catalog_path))['structures']}
        for t in TARGETS:
            for b in t['bases']:
                if b not in bases:
                    errors.append(f"target {t['id']}: base not in sculpture: {b}")
    # every muscle in the curated references gets an everyday name and a one-line action (tools/content/muscle_names.json)
    ref = {}
    for f in sorted(glob.glob(os.path.join(ROOT, 'tools', 'muscle', 'data', '*.json'))):
        for m in json.load(open(f)).get('muscles', []):
            ref[m['base']] = m
    # and how its fibres run, in plain words (tools/muscle/data/fibres.json: the research behind the fibre drawing)
    fibres = {e['base']: e['direction'] for e in
              json.load(open(os.path.join(ROOT, 'tools', 'muscle', 'data', 'fibres.json')))['fibres']}
    muscles = [dict(base=b, name=n, does=d, fibres=fibres.get(b)) for b, (n, d) in NAMES['muscles'].items()]
    errors += [f'no fibre description for {b}' for b in sorted(set(NAMES['muscles']) - set(fibres))]
    errors += [f'no everyday name for {b}' for b in sorted(set(ref) - set(NAMES['muscles']))]
    errors += [f'everyday name for a muscle not in the references: {b}' for b in sorted(set(NAMES['muscles']) - set(ref))]
    if errors:
        print('\n'.join(errors))
        sys.exit(1)
    if PLAIN_MISSING:
        print(f'note: {len(PLAIN_MISSING)} research files have no plain block yet and are left out: {", ".join(PLAIN_MISSING)}')
    out = dict(version=1, targets=TARGETS, muscles=muscles, exercises=EXERCISES, labs=LABS, studies=STUDIES)
    os.makedirs(os.path.join(ROOT, 'Content'), exist_ok=True)
    with open(os.path.join(ROOT, 'Content', 'content.json'), 'w') as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(f'wrote Content/content.json: {len(TARGETS)} targets, {len(EXERCISES)} exercises ({len(research)} with research), '
          f'{len(LABS)} labs, {len(STUDIES)} studies')


if __name__ == '__main__':
    main()
