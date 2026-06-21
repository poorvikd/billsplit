import json
import os

db = {"items":{"Poorvik":{},"Pratheek":{}}}

print()
print("Welcome to Walmart Bill Split Generator")
print("1.Poorvik (P) \n2.Pratheek (R)")
add = input("Enter a to add a person: ")
people = {"P":"Poorvik","R":"Pratheek"}
while add.lower() == 'a':
    name = input("Enter name of the person: ")
    db['items'][name] = {}
    ch = input("Enter Char to represent the person: ")
    while ch in people.keys():
        print("Char already exists")
        ch = input("Enter Char to represent the person: ")
    people[ch] = name
    add = input("Enter a to add a person: ")

choice = input("Enter s to start: ")
if choice.lower() != 's':
    exit()
while choice.lower() == 's':
    try:
        product = input("\nEnter name of the product: ")
        print()
        price = float(input("Enter price of the product: "))
        print()
        buyers = input("Enter names of the buyers seperated by comma: ").split(",")
        print()
        for b in buyers:
            if b not in people.keys():
                print("Invalid name")
                break
            db['items'][people[b]][product] = price/len(buyers)
        print()
        choice = input("Enter s to continue or any other key to exit: ")
    except:
        print("Invalid input")
        choice = input("Enter s to continue or any other key to exit: ")

tax = float(input("Enter tax amount: "))

print()
print("Bill Split")
print("----------")

total = 0
for k,v in db['items'].items():
    person_total = sum(v.values())
    db['items'][k]['total'] = person_total
    total += person_total


db['split'] = {}
for k,v in db['items'].items():
    db['split'][k] = round(v['total'] + (v['total']/total)*tax,2)
    print(k,":",db['split'][k])


db['tax'] = tax
db['total'] = round(total + tax,2)

print('\nTotal:',db['total'])

file_name = input("Enter file name to save the bill: ")

file_name = file_name + ".json"

while os.path.exists(file_name):
    print("File already exists")
    file_name = input("Enter file name to save the bill: ")
else:
    store = file_name.split(" ")[0].strip().lower()
    if store not in os.listdir():
        os.mkdir(store)
    file_name = store + "/" + file_name
    with open(file_name,'w') as f:
        json.dump(db,f,indent=4)
        print("Bill saved successfully")
        

