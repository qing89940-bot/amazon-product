#!/usr/bin/env python3
"""
亚马逊Listing生成后端API服务
===========================
支持: 竞品抓取 | AI分析 | Listing生成 | 图片生成

依赖: pip install flask requests beautifulsoup4 flask-cors

运行: python api_server.py
"""

from flask import Flask, request, jsonify
from flask_cors import CORS
import requests
import json
import re
import os
from bs4 import BeautifulSoup

app = Flask(__name__)
CORS(app)

# 配置
API_CONFIG = {
    "image_api_key": "03081302-a32b-4ce0-8e20-8c2e47cef17a",
    "chat_api_key": "d19cc76b-e765-41f7-ab14-3adcbc77230c",
    "endpoint": "ark.cn-beijing.volces.com"
}


# ================== 竞品抓取 ==================
def scrape_amazon(url_or_asin: str) -> dict:
    """抓取亚马逊产品信息"""
    
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "text/html,application/xhtml+xml",
    }
    
    # 提取ASIN
    asin_match = re.search(r'/dp/([A-Z0-9]{10})', url_or_asin)
    if asin_match:
        asin = asin_match.group(1)
    elif re.match(r'^[A-Z0-9]{10}$', url_or_asin):
        asin = url_or_asin
    else:
        return {"error": "Invalid ASIN or URL"}
    
    url = f"https://www.amazon.com/dp/{asin}"
    
    try:
        resp = requests.get(url, headers=headers, timeout=30)
        soup = BeautifulSoup(resp.content, 'html.parser')
        
        # 标题
        title = ""
        for sel in ['#productTitle', 'h1']:
            e = soup.select_one(sel)
            if e:
                title = e.get_text(strip=True)
                break
        
        # 五点
        bullets = []
        for sel in ['#feature-bullets li', '.a-list-item']:
            for e in soup.select(sel):
                text = e.get_text(strip=True)
                if text and len(text) > 15:
                    bullets.append(text)
        
        # 价格
        price = ""
        for sel in ['.a-price .a-offscreen', '#priceblock_ourprice']:
            e = soup.select_one(sel)
            if e:
                price = e.get_text(strip=True)
                break
        
        # 评分
        rating = ""
        e = soup.select_one('#averageCustomerReviews .a-icon-alt')
        if e:
            m = re.search(r'([\d.]+)\s*out', e.get_text())
            if m:
                rating = m.group(1)
        
        # 评论数
        reviews = ""
        e = soup.select_one('#acrCustomerReviewText')
        if e:
            reviews = e.get_text(strip=True)
        
        # 图片
        image = ""
        e = soup.select_one('#landingImage')
        if e:
            image = e.get('src') or e.get('data-old-hires') or ""
        
        return {
            "success": True,
            "asin": asin,
            "url": url,
            "title": title,
            "bullets": bullets[:5],
            "price": price,
            "rating": rating,
            "reviews": reviews,
            "image": image
        }
        
    except Exception as e:
        return {"success": False, "error": str(e)}


# ================== AI分析 ==================
def analyze_competitor(data: dict) -> str:
    """用AI分析竞品"""
    
    prompt = f"""Analyze this Amazon product and extract key information.

Product: {data.get('title', '')}
Bullets: {', '.join(data.get('bullets', [])[:5])}
Price: {data.get('price', '')}
Rating: {data.get('rating', '')}

Summarize in English:
1. Core value (what makes customers buy)
2. Key features/specs
3. Target audience
4. Keywords customers search for

Be concise:"""
    
    url = f"https://{API_CONFIG['endpoint']}/api/v3/responses"
    
    try:
        resp = requests.post(url, headers={
            "Authorization": f"Bearer {API_CONFIG['chat_api_key']}",
            "Content-Type": "application/json"
        }, json={
            "model": "doubao-seed-2-0-pro-260215",
            "input": [{"role": "user", "content": [{"type": "input_text", "text": prompt}]}]
        }, timeout=60)
        
        result = resp.json()
        if result.get("output"):
            return result["output"]["choices"][0]["message"]["content"]
    except Exception as e:
        return f"Analysis failed: {str(e)}"
    
    return ""


# ================== AI生成 ==================
def generate_listing(product_name: str, features: list, audience: str, 
                    competitor_info: dict = None, template: str = "professional") -> dict:
    """生成Listing文案"""
    
    comp_ref = ""
    if competitor_info:
        comp_ref = f"\n\nCompetitor: {competitor_info.get('title', '')}\nPoints: {', '.join(competitor_info.get('bullets', [])[:3])}"
    
    prompt = f"""Create professional Amazon Listing. 

Product: {product_name}
Features: {', '.join(features)}
Target: {audience}{comp_ref}

Format (JSON):
{{
    "title": "Brand + Keywords + Feature + Size",
    "bullet_points": ["5 bullet points, 10-255 chars each"],
    "description": "500-2000 chars",
    "keywords": ["20 search keywords"]
}}"""
    
    url = f"https://{API_CONFIG['endpoint']}/api/v3/responses"
    
    try:
        resp = requests.post(url, headers={
            "Authorization": f"Bearer {API_CONFIG['chat_api_key']}",
            "Content-Type": "application/json"
        }, json={
            "model": "doubao-seed-2-0-pro-260215",
            "input": [{"role": "user", "content": [{"type": "input_text", "text": prompt}]}]
        }, timeout=60)
        
        result = resp.json()
        content = result.get("output", {}).get("choices", [{}])[0].get("message", {}).get("content", "{}")
        
        match = re.search(r'\{[\s\S]*\}', content)
        if match:
            return json.loads(match[0])
    except Exception as e:
        print(f"Listing生成失败: {e}")
    
    return {
        "title": f"{product_name} - Premium Quality for {audience}",
        "bullet_points": features[:5],
        "description": f"High quality {product_name} designed for {audience}.",
        "keywords": features
    }


def generate_image(prompt: str, size: str = "2K") -> str:
    """生成图片"""
    
    url = f"https://{API_CONFIG['endpoint']}/api/v3/images/generations"
    
    try:
        resp = requests.post(url, headers={
            "Authorization": f"Bearer {API_CONFIG['image_api_key']}",
            "Content-Type": "application/json"
        }, json={
            "model": "doubao-seedream-5-0-260128",
            "prompt": prompt,
            "size": size,
            "watermark": True
        }, timeout=120)
        
        result = resp.json()
        if result.get("data"):
            return result["data"][0].get("url", "")
    except Exception as e:
        print(f"图片生成失败: {e}")
    
    return ""


# ================== API路由 ==================

@app.route('/api/scrape', methods=['POST'])
def scrape():
    """竞品抓取API"""
    data = request.json
    url = data.get('url', '')
    
    if not url:
        return jsonify({"error": "URL is required"}), 400
    
    result = scrape_amazon(url)
    return jsonify(result)


@app.route('/api/analyze', methods=['POST'])
def analyze():
    """AI分析竞品API"""
    data = request.json
    competitor_data = data.get('competitor_data', {})
    
    if not competitor_data:
        return jsonify({"error": "Competitor data is required"}), 400
    
    analysis = analyze_competitor(competitor_data)
    return jsonify({"analysis": analysis})


@app.route('/api/listing', methods=['POST'])
def create_listing():
    """生成Listing API"""
    data = request.json
    
    result = generate_listing(
        product_name=data.get('product_name', ''),
        features=data.get('features', []),
        audience=data.get('audience', ''),
        competitor_info=data.get('competitor_info'),
        template=data.get('template', 'professional')
    )
    
    return jsonify(result)


@app.route('/api/image', methods=['POST'])
def create_image():
    """生成图片 API"""
    data = request.json
    
    prompt = data.get('prompt', '')
    size = data.get('size', '2K')
    
    if not prompt:
        return jsonify({"error": "Prompt is required"}), 400
    
    url = generate_image(prompt, size)
    
    if url:
        return jsonify({"url": url})
    else:
        return jsonify({"error": "Image generation failed"}), 500


@app.route('/api/workflow', methods=['POST'])
def full_workflow():
    """完整工作流API"""
    data = request.json
    
    result = {
        "success": True,
        "competitor": {},
        "listing": {},
        "images": {}
    }
    
    # 1. 抓取竞品
    competitor_url = data.get('competitor_url')
    if competitor_url:
        comp_data = scrape_amazon(competitor_url)
        if comp_data.get("success"):
            result["competitor"] = comp_data
            # AI分析
            analysis = analyze_competitor(comp_data)
            result["competitor"]["analysis"] = analysis
    
    # 2. 生成Listing
    result["listing"] = generate_listing(
        product_name=data.get('product_name', ''),
        features=data.get('features', []),
        audience=data.get('audience', ''),
        competitor_info=result.get("competitor"),
        template=data.get('template', 'professional')
    )
    
    # 3. 生成主图
    main_prompt = data.get('main_prompt', f"Product photo of {data.get('product_name', '')}, white background")
    result["images"]["main"] = generate_image(main_prompt, data.get('size', '2K'))
    
    # 4. 生成A+
    aplus_prompt = data.get('aplus_prompt', f"Amazon A+ infographic, {result['listing'].get('bullet_points', [''])[0]}")
    result["images"]["aplus"] = generate_image(aplus_prompt, data.get('size', '2K'))
    
    return jsonify(result)


# ================== 启动 ==================
if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    print(f"""
🚀 亚马逊Listing API服务启动中...
   
   访问: http://localhost:{port}
   
   API接口:
   - POST /api/scrape         竞品抓取
   - POST /api/analyze        AI分析
   - POST /api/listing        生成Listing
   - POST /api/image         生成图片
   - POST /api/workflow      完整工作流
    """)
    
    app.run(host='0.0.0.0', port=port, debug=True)
