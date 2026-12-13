"""Decode only checksum-valid PN532 card detection responses, excluding HID padding."""
def response_body(data):
    data=bytes(data)
    if len(data)<10 or data[1]!=0xE2 or data[2:5]!=b'\x00\x00\xff':
        return None
    length=data[5]
    if length==0 or (length+data[6])&255:
        return None
    end=7+length
    if len(data)<end+2 or data[end+1]!=0 or (sum(data[7:end])+data[end])&255:
        return None
    body=data[7:end]
    return body

def decode_card_report(data):
    body=response_body(data)
    if body is None:
        return None
    if len(body)<4 or body[:2]!=b'\xd5\x4b' or body[2]!=1:
        return None
    target=body[4:]
    # FeliCa response: length, response code 01, IDm(8), PMm(8), optional system code.
    if len(target)>=18 and target[0] in (18,20) and target[1]==1 and len(target)>=target[0]:
        return {'technology':'FeliCa','id':target[2:10].hex().upper()}
    # ISO14443A target: SENS_RES(2), SEL_RES(1), UID length(1), UID.
    if len(target)>=4 and target[3] in (4,7,10) and len(target)>=4+target[3]:
        return {'technology':'ISO14443A','id':target[4:4+target[3]].hex().upper()}
    return None

class Presence:
    def __init__(self):
        self.card=None
        self.misses=0

    def update(self, cards):
        if cards:
            self.misses=0
            card=cards[0]
            if card!=self.card:
                old=self.card
                self.card=card
                return ([('remove',old)] if old else [])+[('tap',card)]
        else:
            self.misses+=1
            if self.card and self.misses>=2:
                old=self.card
                self.card=None
                return [('remove',old)]
        return []
