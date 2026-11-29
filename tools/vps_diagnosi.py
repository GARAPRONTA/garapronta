"""Diagnosi: markup JCityGov attorno a data-documento, e URL di risorsa Liferay."""
import sys, re
sys.path.insert(0, "/opt/garapronta")
import documenti
url = "https://sestrilevante.trasparenza-valutazione-merito.it/web/trasparenza/papca-g/-/papca/display/3214513"
st, h, body, fu = documenti._get(url)
html = body.decode("utf-8", "ignore")
i = html.find('documento="54460"')
print("### contesto data-documento:")
print(html[max(0, i - 1500): i + 1500])
print("\n### URL di risorsa Liferay (p_p_resource / serveResource):")
for m in re.findall(r'(https?://[^"\'\s]*p_p_(?:resource_id|lifecycle)[^"\'\s]*)', html)[:6]:
    print("  ", m[:300])
for m in re.findall(r'(resourceURL|createResourceURL|serveResource)[^;]{0,200}', html)[:6]:
    print("  ", m[:200])
