"""Explicit data-domain declarations; no executable expressions."""
from .store import load

def load_profile(path):
    profile=load(path)
    required={'schema_version','profile_id','profile_version','allowed_properties','critical_fields','example_only'}
    extra={'field_rules','property_rules','publication','views'} if isinstance(profile,dict) and profile.get('schema_version')=='materials-profile/1.1' else set()
    optional={'extraction_scope','domain_label'} if extra else set()
    if not isinstance(profile,dict) or not required|extra<=set(profile) or set(profile)-required-extra-optional:raise ValueError('Invalid domain profile fields')
    if any(not isinstance(profile[k],str) or not profile[k].strip() for k in optional & set(profile)):raise ValueError('Invalid domain label or extraction scope')
    if profile['schema_version'] not in ('materials-profile/1.0','materials-profile/1.1'):raise ValueError('Unsupported domain profile')
    for key in ('profile_id','profile_version'):
        if not isinstance(profile[key],str) or not profile[key]:raise ValueError('Profile identity required')
    if not isinstance(profile['critical_fields'],list) or any(not isinstance(p,str) or not p.startswith('/') for p in profile['critical_fields']):raise ValueError('Critical fields must be JSON pointers')
    if not isinstance(profile['allowed_properties'],dict) or not profile['allowed_properties']:raise ValueError('Properties required')
    for name,units in profile['allowed_properties'].items():
        if not isinstance(name,str) or not name or not isinstance(units,list) or not units or any(not isinstance(u,str) or not u for u in units):raise ValueError('Invalid property/unit declaration')
    if type(profile['example_only']) is not bool:raise ValueError('Explicit example status required')
    if extra:
        from .field_rules import validate_extension_profile
        validate_extension_profile(profile)
    return profile
