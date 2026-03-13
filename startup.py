# -*- coding: utf-8 -*-
"""
This script sets up API endpoints for a pyRevit extension.
It uses the 'bottle' web framework to handle HTTP requests.
"""

from pyrevit import routes
from Autodesk.Revit.DB import UnitUtils, Structure, XYZ, Transaction, FilteredElementCollector, BuiltInCategory, UnitTypeId, Family

api = routes.API('my-api')

def changefrommeter(number):
    ### ถ้าเป็น Version 2021+
    return UnitUtils.ConvertToInternalUnits(number, UnitTypeId.Meters)

## ถ้ามี Material ชื่อ นั้นๆอยู่แล้วให้ return ElementId กลับมา ถ้าไม่มี return None
def GetMaterialId(doc, name):
    mats = FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_Materials).WhereElementIsNotElementType().ToElements()
    for mat in mats:
        if mat.Name == name:
            return mat.Id
    return None





@api.route('/')
def index(doc, request):
    """
    Handles the root endpoint of the API.
    """
    return {"message": "Welcome to my API!"}
# This decorator registers the '/my-endpoint' route.
# The 'methods="POST"' argument ensures it only responds to POST requests.
@api.route('/my-endpoint', methods=['POST'])
def my_post_handler(doc, request):
    """
    Handles incoming POST requests to /my-endpoint. 
    """
    request = request.data
    # You can access the JSON body of the POST request like this:
    try:
        data = request['data']
        ## กำหนด Type ที่เป็น NonStructural
        s_type = Structure.StructuralType.NonStructural

        ## กำหนด ตำแหน่งเริ่มต้น
        loc = XYZ(0,0,0)
        family_name = "function_mass"
        collector = FilteredElementCollector(doc).OfClass(Family)
        family = next((f for f in collector if f.Name == family_name and f.FamilyCategory and f.FamilyCategory.Id.IntegerValue == int(BuiltInCategory.OST_GenericModel)), None)
        symbol_ids = family.GetFamilySymbolIds()
        first_symbol = doc.GetElement(list(symbol_ids)[0])
        # --- PLACEHOLDER FOR YOUR FUNCTION ---
        t = Transaction(doc)
        t.Start('Create Box')
        x = changefrommeter(0)  ## กำหนดค่าเริ่มต้นแกน x
        for item in data:  ## loop แต่ละบรรทัด
            name = item['name']#.encode("utf-8")
            print(name)
            area = item['area']
            width = area**0.5
            y = 0  ## เริ่มค่า y ที่ 0 
            width = float(width)
            length = float(width)
            height = float(3.5)
            count = int(1)
            for c in range(count):  ## loop ตามจำนวน count
                loc = XYZ(changefrommeter(x), changefrommeter((5+length)*c), 0)  ## ให้ เว้นระยะไปในแกน Y ทีละ 5+ความยาว
                new_box = doc.Create.NewFamilyInstance(loc, first_symbol, s_type)  ## สร้าง Family ขึ้นมาในตำแหน่งที่กำหนด
                new_box.LookupParameter('Width').Set(changefrommeter(width))  ## กำหนด Parameter
                new_box.LookupParameter('Length').Set(changefrommeter(length))  ## กำหนด Parameter
                new_box.LookupParameter('Height').Set(changefrommeter(height))  ## กำหนด Parameter
                new_box.LookupParameter('Name').Set(name)
            x += changefrommeter(5)  ## เว้นระยะแกน x เพิ่ม

        t.Commit()
        return {"status": "success", "message": "Boxes created successfully."}

    except Exception as e:
        # Handle potential errors, e.g., if the request body is not valid JSON.
        return {"status": "error", "message": str(e)}

# --- Placeholder for your custom function ---
# def your_custom_function(data):
#     """
#     This is where you process the data received from the POST request.
#     """
#     # ... your logic here ...
#     processed_data = {"processed": True, "input_keys": list(data.keys())}
#     return processed_data
