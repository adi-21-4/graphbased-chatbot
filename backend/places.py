"""Finds the states a question names, directly or through a city or district.

The schemes only go down to state level, and small models guess a state with a similar name: Nagaland for Nagpur.
Names shared by two states, such as Aurangabad, Bilaspur and Hamirpur, are left out on purpose.
"""
import re

# State -> other names for it, then its cities and districts. State names match the graph.
PLACES = {
    "Andaman and Nicobar Islands": "andaman, nicobar, port blair",
    "Andhra Pradesh": "andhra, visakhapatnam, vizag, vijayawada, guntur, nellore, kurnool, tirupati, rajahmundry, "
                      "kakinada, anantapur, kadapa, eluru, ongole, srikakulam, vizianagaram, chittoor, amaravati city",
    "Arunachal Pradesh": "arunachal, itanagar, tawang, ziro, pasighat",
    "Assam": "guwahati, dibrugarh, silchar, jorhat, tezpur, nagaon, tinsukia, kamrup, barpeta, bongaigaon, dhubri",
    "Bihar": "patna, gaya, bhagalpur, muzaffarpur, darbhanga, purnia, begusarai, nalanda, saran, siwan, vaishali, "
             "samastipur, madhubani, sitamarhi, katihar, rohtas, munger, saharsa, champaran, motihari, bettiah",
    "Chandigarh": "",
    "Chhattisgarh": "raipur, bhilai, durg, korba, raigarh, jagdalpur, bastar, ambikapur, rajnandgaon, dantewada",
    "Delhi": "new delhi, dwarka, rohini",
    "Goa": "panaji, panjim, margao, vasco da gama, mapusa",
    "Gujarat": "ahmedabad, surat, vadodara, baroda, rajkot, bhavnagar, jamnagar, junagadh, gandhinagar, kutch, bhuj, "
               "anand district, bharuch, mehsana, porbandar, navsari, valsad, banaskantha, amreli, morbi, dahod",
    "Haryana": "gurugram, gurgaon, faridabad, panipat, ambala, karnal, hisar, rohtak, sonipat, panchkula, "
               "yamunanagar, kurukshetra, bhiwani, sirsa, rewari, jhajjar, mewat",
    "Himachal Pradesh": "himachal, shimla, manali, dharamshala, kangra, solan, mandi district, kullu, chamba, kinnaur",
    "Jammu and Kashmir": "jammu, kashmir, j&k, srinagar, anantnag, baramulla, udhampur, kathua, pulwama",
    "Jharkhand": "ranchi, jamshedpur, dhanbad, bokaro, hazaribagh, deoghar, giridih, dumka, palamu",
    "Karnataka": "bengaluru, bangalore, mysuru, mysore, mangaluru, mangalore, hubballi, hubli, dharwad, belagavi, "
                 "belgaum, kalaburagi, gulbarga, davanagere, ballari, bellary, shivamogga, tumakuru, udupi, raichur",
    "Kerala": "thiruvananthapuram, trivandrum, kochi, cochin, ernakulam, kozhikode, calicut, thrissur, kollam, "
              "kannur, alappuzha, palakkad, kottayam, malappuram, wayanad, idukki, kasaragod",
    "Ladakh": "leh, kargil",
    "Lakshadweep": "kavaratti",
    "Madhya Pradesh": "bhopal, indore, gwalior, jabalpur, ujjain, rewa, satna, ratlam, dewas, chhindwara, "
                      "hoshangabad, narmadapuram, khandwa, shivpuri, vidisha, morena, bhind",
    "Maharashtra": "mumbai, bombay, pune, nagpur, nashik, nasik, thane, solapur, kolhapur, amravati, nanded, sangli, "
                   "satara, jalgaon, akola, latur, dhule, ahmednagar, ahilyanagar, chandrapur, parbhani, ratnagiri, "
                   "raigad, palghar, beed, yavatmal, wardha, gadchiroli, navi mumbai, chhatrapati sambhajinagar",
    "Manipur": "imphal, churachandpur, ukhrul",
    "Meghalaya": "shillong, tura, garo hills, khasi hills, jaintia hills",
    "Mizoram": "aizawl, lunglei",
    "Nagaland": "kohima, dimapur, mokokchung",
    "Odisha": "orissa, bhubaneswar, cuttack, rourkela, sambalpur, berhampur, balasore, koraput, kalahandi, ganjam, "
              "mayurbhanj, puri district",
    "Puducherry": "pondicherry, karaikal, yanam",
    "Punjab": "ludhiana, amritsar, jalandhar, patiala, bathinda, mohali, pathankot, hoshiarpur, moga, firozpur, "
              "gurdaspur, sangrur",
    "Rajasthan": "jaipur, jodhpur, udaipur, kota, ajmer, bikaner, alwar, bharatpur, sikar, bhilwara, barmer, "
                 "jaisalmer, pali district, nagaur, churu, jhunjhunu, banswara, tonk, chittorgarh",
    "Sikkim": "gangtok, namchi",
    "Tamil Nadu": "tamilnadu, chennai, madras, coimbatore, madurai, tiruchirappalli, trichy, salem, tirunelveli, "
                  "erode, vellore, thanjavur, thoothukudi, tuticorin, dindigul, kanyakumari, kanchipuram, tiruppur",
    "Telangana": "hyderabad, warangal, nizamabad, karimnagar, khammam, mahabubnagar, nalgonda, adilabad, "
                 "secunderabad, medak, siddipet",
    "Dadra and Nagar Haveli and Daman and Diu": "dadra, nagar haveli, daman, diu, silvassa",
    "Tripura": "agartala",
    "Uttar Pradesh": "lucknow, kanpur, varanasi, banaras, agra, prayagraj, allahabad, meerut, ghaziabad, noida, "
                     "bareilly, aligarh, moradabad, gorakhpur, jhansi, ayodhya, faizabad, mathura, saharanpur, "
                     "muzaffarnagar, azamgarh, mirzapur, sultanpur, barabanki, sitapur, etawah, ballia, basti district",
    "Uttarakhand": "uttaranchal, dehradun, haridwar, nainital, rishikesh, haldwani, almora, pithoragarh, "
                   "udham singh nagar, rudrapur, roorkee, chamoli, uttarkashi, tehri, pauri",
    "West Bengal": "bengal, kolkata, calcutta, howrah, darjeeling, siliguri, asansol, durgapur, murshidabad, "
                   "malda, nadia, hooghly, midnapore, bardhaman, burdwan, birbhum, bankura, purulia, jalpaiguri",
}
# These would match ordinary words in lower case.
INITIALS = {"UP": "Uttar Pradesh", "MP": "Madhya Pradesh", "AP": "Andhra Pradesh", "TN": "Tamil Nadu",
            "WB": "West Bengal", "HP": "Himachal Pradesh", "UK": "Uttarakhand", "JK": "Jammu and Kashmir"}

STATE_OF = {name.lower(): state for state, others in PLACES.items()
            for name in (state, *filter(None, others.split(", ")))}
# Longest first, so "navi mumbai" and "udham singh nagar" match whole.
ANY_PLACE = re.compile(r"\b(" + "|".join(sorted(map(re.escape, STATE_OF), key=len, reverse=True)) + r")\b", re.I)
ANY_INITIALS = re.compile(r"\b(" + "|".join(INITIALS) + r")\b")


def find_places(text):
    """Returns (states named in the text, the words used for them), both in order."""
    text = text.replace(" & ", " and ")
    found = [(m.start(), STATE_OF[m[1].lower()], m[1].lower()) for m in ANY_PLACE.finditer(text)]
    found += [(m.start(), INITIALS[m[1]], m[1].lower()) for m in ANY_INITIALS.finditer(text)]
    found.sort()
    return list(dict.fromkeys(state for _, state, _ in found)), [word for _, _, word in found]
