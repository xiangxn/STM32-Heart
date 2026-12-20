import re
def tokenize(s):
    i=0; n=len(s)
    while i<n:
        c=s[i]
        if c in '()':
            yield c; i+=1
        elif c=='"':
            j=i+1; buf=[]
            while j<n:
                if s[j]=='\\': buf.append(s[j+1]); j+=2; continue
                if s[j]=='"': break
                buf.append(s[j]); j+=1
            yield ('STR',''.join(buf)); i=j+1
        elif c.isspace():
            i+=1
        else:
            j=i
            while j<n and not s[j].isspace() and s[j] not in '()"': j+=1
            yield ('ATOM',s[i:j]); i=j
def parse(s):
    stack=[]; cur=None; root=None
    for tok in tokenize(s):
        if tok=='(':
            new=[]
            if cur is not None: cur.append(new)
            else: root=new
            stack.append(new); cur=new
        elif tok==')':
            stack.pop(); cur=stack[-1] if stack else None
        else:
            cur.append(tok[1])
    return root
def find_all(node,key):
    return [x for x in node if isinstance(x,list) and x and x[0]==key]
def find(node,key):
    r=find_all(node,key); return r[0] if r else None
def atoms(node): return [x for x in node[1:] if isinstance(x,str)]
