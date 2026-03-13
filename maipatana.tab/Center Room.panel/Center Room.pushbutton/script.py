# -*- coding: utf-8 -*-

import clr
clr.AddReference('RevitAPI')
from Autodesk.Revit.DB import *

# กำหนดตัวแปรสำหรับ Document และ Active View ปัจจุบัน
uidoc = __revit__.ActiveUIDocument
doc = uidoc.Document
active_view = doc.ActiveView

# แก้ไขตรงนี้: ใช้ SpatialElementTag แทน RoomTag ตามที่ Revit API ต้องการ
collector = FilteredElementCollector(doc, active_view.Id)
room_tags = collector.OfCategory(BuiltInCategory.OST_RoomTags).OfClass(SpatialElementTag).ToElements()

t = Transaction(doc, "Center Room Tags in View")
t.Start()

moved_count = 0

for tag in room_tags:
    # ตรวจสอบว่า tag ตัวนี้มี Property 'Room' และไม่ได้เป็น Orphaned tag
    if hasattr(tag, 'Room') and tag.Room is not None:
        room = tag.Room
        
        # ตรวจสอบว่าห้องถูกวางลงในโมเดลแล้ว (มี Location)
        if room.Location is not None and isinstance(room.Location, LocationPoint):
            room_center = room.Location.Point
            
            # ตรวจสอบตำแหน่งปัจจุบันของ Tag
            if tag.Location is not None and isinstance(tag.Location, LocationPoint):
                # ปิดเส้น Leader ก่อนย้าย
                tag.HasLeader = False
                
                # หาค่า Vector ระยะห่างระหว่างจุดศูนย์กลางห้อง กับตำแหน่งปัจจุบันของ Tag
                tag_current_pos = tag.Location.Point
                translation_vector = room_center - tag_current_pos
                
                # ถ้าระยะห่างไม่เท่ากับศูนย์ (คือไม่ได้อยู่ตรงกลางอยู่แล้ว) ให้ทำการย้าย
                if not translation_vector.IsZeroLength():
                    ElementTransformUtils.MoveElement(doc, tag.Id, translation_vector)
                    moved_count += 1

t.Commit()

