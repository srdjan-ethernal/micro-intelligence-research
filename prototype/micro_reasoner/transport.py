"""Opt-in loopback llama.cpp transport. Never starts a server or downloads weights."""
from __future__ import annotations
from dataclasses import dataclass
import ipaddress
import json
import urllib.request
from urllib.parse import urlsplit
from .domain import ValidationError

MODELS={
    '0.5b':dict(id='Qwen/Qwen2.5-0.5B-Instruct',parameters=490000000,layers=24,hidden=896),
    '1.5b':dict(id='Qwen/Qwen2.5-1.5B-Instruct',parameters=1540000000,layers=28,hidden=1536),
}

@dataclass(frozen=True)
class Completion:
    action: dict
    prompt_tokens: int
    completion_tokens: int
    finish_reason: str
    served_model: str

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): raise ValidationError('Redirects are disabled for the local model transport')

class LocalLlama:
    def __init__(self,base_url,model,*,enabled=False,timeout=60):
        if model not in MODELS: raise ValidationError('Unknown model profile')
        parsed=urlsplit(base_url)
        if parsed.scheme!='http' or parsed.username or parsed.password or parsed.query or parsed.fragment or parsed.path not in ('','/'):
            raise ValidationError('Use a root HTTP loopback URL without credentials, query or path')
        host=parsed.hostname
        try: loopback=ipaddress.ip_address(host).is_loopback
        except ValueError: loopback=host=='localhost'
        if not loopback or parsed.port is None: raise ValidationError('An explicit loopback host and port are required')
        self.base=base_url.rstrip('/');self.model=MODELS[model]['id'];self.enabled=enabled;self.timeout=timeout
        self.opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())

    def _request(self,path,payload=None):
        if not self.enabled: raise ValidationError('Model transport disabled. Explicit --enable-inference is required.')
        body=None if payload is None else json.dumps(payload,ensure_ascii=False).encode()
        req=urllib.request.Request(self.base+path,data=body,headers={'Content-Type':'application/json'})
        with self.opener.open(req,timeout=self.timeout) as response:
            raw=response.read(2_000_001)
        if len(raw)>2_000_000: raise ValidationError('Model response exceeds size limit')
        value=json.loads(raw)
        if not isinstance(value,dict): raise ValidationError('Expected an object from the model server')
        return value

    def check_model(self):
        value=self._request('/v1/models')
        if self.model not in {item.get('id') for item in value.get('data',[]) if isinstance(item,dict)}:
            raise ValidationError('Server must expose the exact model profile ID as its alias; loaded weights are not verified by this ID')

    def count_tokens(self,messages):
        formatted=self._request('/apply-template',{'messages':messages}).get('prompt')
        if not isinstance(formatted,str): raise ValidationError('Server does not support /apply-template')
        tokens=self._request('/tokenize',{'content':formatted,'add_special':False,'parse_special':True}).get('tokens')
        if not isinstance(tokens,list) or any(type(t) is not int for t in tokens): raise ValidationError('Server does not support integer token IDs')
        return len(tokens)

    def complete(self,messages,max_tokens):
        result=self._request('/v1/chat/completions',dict(model=self.model,messages=messages,max_tokens=max_tokens,temperature=0,seed=42,response_format={'type':'json_object'},stream=False))
        choices=result.get('choices',[])
        if not isinstance(choices,list) or len(choices)!=1: raise ValidationError('Expected exactly one model choice')
        content=choices[0].get('message',{}).get('content')
        if not isinstance(content,str): raise ValidationError('Missing model response content')
        action=json.loads(content)
        if not isinstance(action,dict): raise ValidationError('Model action must be a JSON object')
        usage=result.get('usage',{});prompt=usage.get('prompt_tokens');output=usage.get('completion_tokens')
        if type(prompt) is not int or type(output) is not int or min(prompt,output)<0: raise ValidationError('Missing token usage')
        return Completion(action,prompt,output,choices[0].get('finish_reason','unknown'),result.get('model','unknown'))
