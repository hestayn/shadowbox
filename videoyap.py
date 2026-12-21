# video/kare/*.png -> shadowbox_tanitim.mp4   (blender -b -noaudio -P videoyap.py)
import bpy, glob, os
KOK = os.path.dirname(os.path.abspath(__file__))
kareler = sorted(glob.glob(f'{KOK}/video/kare/[0-9][0-9][0-9][0-9].png'))
sc = bpy.context.scene
sc.sequence_editor_create()
s = sc.sequence_editor.sequences.new_image('kare', kareler[0], 1, 1)
for p in kareler[1:]:
    s.elements.append(os.path.basename(p))
sc.frame_start, sc.frame_end = 1, len(kareler)
r = sc.render
r.resolution_x, r.resolution_y, r.fps = 1080, 1920, 24
sc.view_settings.view_transform = 'Standard'
r.image_settings.file_format = 'FFMPEG'
r.ffmpeg.format, r.ffmpeg.codec = 'MPEG4', 'H264'
r.ffmpeg.constant_rate_factor, r.ffmpeg.gopsize = 'HIGH', 24
r.filepath = f'{KOK}/shadowbox_tanitim.mp4'
r.use_file_extension = False
bpy.ops.render.render(animation=True)
