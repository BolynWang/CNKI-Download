import re
import time
import sys
import os
from selenium import webdriver
from selenium.webdriver.edge.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.edge.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.keys import Keys
from webdriver_manager.microsoft import EdgeChromiumDriverManager

# 全局变量，用于缓存找到的元素选择器
cached_search_box_selector = None
cached_search_button_selector = None

def extract_papers_from_ris(filename):
    """从RIS文件中提取完整的文献信息"""
    try:
        with open(filename, "r", encoding="utf-8") as f:
            ris_text = f.read()
        
        # 按条目分割
        entries = re.split(r'\nER\s*-\s*\n', ris_text)
        papers = []
        
        for entry in entries:
            if not entry.strip():
                continue
                
            paper = {}
            
            # 提取标题
            title_match = re.search(r'^TI\s+-\s+(.*)', entry, re.MULTILINE)
            if not title_match:
                title_match = re.search(r'^T1\s+-\s+(.*)', entry, re.MULTILINE)
            
            if title_match:
                paper['title'] = title_match.group(1).strip()
            else:
                continue  # 没有标题的跳过
            
            # 提取作者
            authors = re.findall(r'^AU\s+-\s+(.*)', entry, re.MULTILINE)
            if authors:
                paper['authors'] = authors[:3]  # 只取前3个作者
            else:
                paper['authors'] = []
            
            # 提取期刊/会议名
            journal_match = re.search(r'^T2\s+-\s+(.*)', entry, re.MULTILINE)
            if journal_match:
                paper['journal'] = journal_match.group(1).strip()
            else:
                paper['journal'] = ""
            
            # 提取年份
            year_match = re.search(r'^PY\s+-\s+(\d{4})', entry, re.MULTILINE)
            if year_match:
                paper['year'] = year_match.group(1)
            else:
                paper['year'] = ""
            
            papers.append(paper)
        
        return papers
        
    except FileNotFoundError:
        print(f"❌ 未找到 RIS 文件: {filename}")
        return []
    except Exception as e:
        print(f"❌ 读取 RIS 文件时出错: {e}")
        return []

def format_paper_info(paper):
    """格式化文献信息用于显示"""
    title = paper['title']
    authors = paper.get('authors', [])
    journal = paper.get('journal', '')
    year = paper.get('year', '')
    
    # 格式化作者信息
    if authors:
        if len(authors) > 2:
            author_str = f"{authors[0]} 等"
        else:
            author_str = ", ".join(authors)
    else:
        author_str = "未知作者"
    
    # 组合信息
    info_parts = []
    if author_str:
        info_parts.append(f"作者: {author_str}")
    if journal:
        info_parts.append(f"期刊: {journal}")
    if year:
        info_parts.append(f"年份: {year}")
    
    return " | ".join(info_parts) if info_parts else "信息不完整"

def find_search_elements(driver, wait):
    """查找搜索框和搜索按钮，并缓存选择器"""
    global cached_search_box_selector, cached_search_button_selector
    
    # 如果已经缓存了选择器，直接使用
    if cached_search_box_selector and cached_search_button_selector:
        try:
            search_box = driver.find_element(By.CSS_SELECTOR, cached_search_box_selector)
            search_button = driver.find_element(By.CSS_SELECTOR, cached_search_button_selector)
            if search_box.is_displayed() and search_button.is_displayed():
                print(f"✅ 使用缓存的选择器: 搜索框({cached_search_box_selector}), 搜索按钮({cached_search_button_selector})")
                return search_box, search_button
        except:
            print("⚠️  缓存的选择器失效，重新查找...")
            cached_search_box_selector = None
            cached_search_button_selector = None
    
    # 查找搜索框
    search_selectors = [
        "input[placeholder*='请输入检索词']",
        "input[name='txt_1_value']", 
        ".search-input input",
        "#txt_1_value",
        "input[type='text'][class*='search']"
    ]
    
    search_box = None
    for selector in search_selectors:
        try:
            search_box = wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, selector)))
            cached_search_box_selector = selector
            print(f"✅ 找到搜索框并缓存: {selector}")
            break
        except:
            continue
    
    if not search_box:
        print("❌ 未找到搜索框")
        return None, None
    
    # 查找搜索按钮
    search_button_selectors = [
        "button[type='submit']",
        ".search-btn",
        "input[type='submit']",
        "button[onclick*='search']",
        ".btn-search"
    ]
    
    search_button = None
    for selector in search_button_selectors:
        try:
            search_button = driver.find_element(By.CSS_SELECTOR, selector)
            if search_button.is_displayed() and search_button.is_enabled():
                cached_search_button_selector = selector
                print(f"✅ 找到搜索按钮并缓存: {selector}")
                break
        except:
            continue
    
    return search_box, search_button

def search_paper_on_cnki(driver, paper, idx, total):
    """在CNKI上搜索单篇文献"""
    title = paper['title']
    paper_info = format_paper_info(paper)
    
    print(f"\n{'='*100}")
    print(f"[{idx}/{total}] 正在搜索文献")
    print(f"📄 标题: {title}")
    print(f"📋 详情: {paper_info}")
    print(f"{'='*100}")
    
    try:
        # 如果不是第一次搜索，回到搜索页面
        if idx > 1:
            print("🔄 返回CNKI搜索页面...")
            driver.get("https://kns.cnki.net/kns8s/search")
            time.sleep(2)
        
        # 等待页面加载
        wait = WebDriverWait(driver, 15)
        
        # 使用优化的元素查找方法
        search_box, search_button = find_search_elements(driver, wait)
        
        if not search_box:
            print("❌ 未找到搜索框")
            return False
        
        # 清空搜索框并输入标题
        print("📝 输入搜索标题...")
        search_box.clear()
        search_box.send_keys(title)
        time.sleep(1)
        
        # 点击搜索按钮或按回车
        if search_button:
            print("🔍 点击搜索按钮...")
            driver.execute_script("arguments[0].click();", search_button)
        else:
            print("🔍 按回车键执行搜索...")
            search_box.send_keys(Keys.RETURN)
        
        # 等待搜索结果页面加载
        print("⏳ 等待搜索结果加载...")
        time.sleep(5)
        
        # 检查是否有搜索结果
        try:
            # 等待搜索结果出现
            WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.TAG_NAME, "body"))
            )
            
            # 检查是否有结果
            if "共找到" in driver.page_source or "条结果" in driver.page_source:
                print("✅ 搜索完成，找到相关结果")
                
                # 尝试自动进入详情页面并下载
                if auto_download_paper(driver, title, paper_info):
                    return True
                else:
                    # 如果自动下载失败，回退到手动模式
                    print("🔄 自动下载失败，切换到手动模式")
                    manual_download_instructions(title, paper_info, idx, total)
                    return True
            else:
                print("⚠️  可能没有找到相关结果，请检查浏览器")
                print(f"🔍 搜索的标题: {title}")
                input(f"\n按回车键继续搜索下一篇文献 ({idx}/{total} 已完成)...")
                return False
            
        except Exception as e:
            print(f"⚠️  搜索结果页面异常：{e}")
            return False
            
    except Exception as e:
        print(f"❌ 搜索失败：{e}")
        return False

def auto_download_paper(driver, title, paper_info):
    """尝试自动进入详情页面并下载PDF"""
    try:
        print("🤖 尝试自动下载...")
        
        # 查找第一个文章标题链接
        article_selectors = [
            "a[href*='/kcms2/article/abstract']",
            "a[href*='/kms/detail/']",
            ".result-table-list .name a",
            ".result-table .title a",
            "tbody tr td:nth-child(2) a"
        ]
        
        article_link = None
        for selector in article_selectors:
            try:
                article_links = driver.find_elements(By.CSS_SELECTOR, selector)
                if article_links and len(article_links) > 0:
                    article_link = article_links[0]
                    print(f"✅ 找到文章链接: {selector}")
                    break
            except:
                continue
        
        if not article_link:
            print("❌ 未找到文章链接")
            return False
        
        # 点击进入详情页
        print("👆 点击进入文章详情页...")
        driver.execute_script("arguments[0].click();", article_link)
        time.sleep(3)
        
        # 等待详情页加载
        WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.TAG_NAME, "body"))
        )
        
        # 查找PDF下载按钮
        pdf_download_selectors = [
            "a[href*='download'][title*='PDF']",
            "a[title='PDF下载']",
            "a:contains('PDF下载')",
            ".btn-dlpdf",
            "a[onclick*='downloadPdf']",
            "a[href*='pdf']"
        ]
        
        pdf_button = None
        for selector in pdf_download_selectors:
            try:
                if ':contains(' in selector:
                    # 使用XPath查找包含特定文本的元素
                    pdf_buttons = driver.find_elements(By.XPATH, f"//a[contains(text(), 'PDF下载')]")
                else:
                    pdf_buttons = driver.find_elements(By.CSS_SELECTOR, selector)
                
                if pdf_buttons and len(pdf_buttons) > 0:
                    pdf_button = pdf_buttons[0]
                    print(f"✅ 找到PDF下载按钮: {selector}")
                    break
            except:
                continue
        
        if pdf_button:
            print("📥 点击PDF下载按钮...")
            driver.execute_script("arguments[0].click();", pdf_button)
            time.sleep(2)
            
            print("✅ PDF下载已启动")
            print("\n" + "="*60)
            print("🎉 自动下载成功！")
            print(f"📄 标题: {title}")
            print(f"📋 详情: {paper_info}")
            print("="*60)
            print("💾 请检查浏览器下载进度，确认文件下载完成")
            
            # 等待用户确认下载完成
            input("\n✅ 下载完成后按回车键继续下一篇文献...")
            return True
        else:
            print("❌ 未找到PDF下载按钮")
            return False
            
    except Exception as e:
        print(f"❌ 自动下载过程中出错: {e}")
        return False

def manual_download_instructions(title, paper_info, idx, total):
    """显示手动下载指引"""
    print("\n" + "="*60)
    print("💡 请手动下载此文献:")
    print(f"📄 标题: {title}")
    print(f"📋 详情: {paper_info}")
    print("="*60)
    print("📋 手动操作步骤：")
    print("   1. 🔍 在搜索结果中找到匹配的文献")
    print("   2. 👆 点击文献标题进入详情页")
    print("   3. 📥 在详情页寻找'PDF下载'按钮 (绿色按钮)")
    print("   4. 💾 点击下载按钮保存文件")
    print("   5. ✅ 完成后回到终端按回车继续下一篇")
    print("="*60)
    
    # 等待用户操作
    input(f"\n按回车键继续搜索下一篇文献 ({idx}/{total} 已完成)...")

def get_ris_file_path():
    """交互式获取RIS文件路径"""
    print("🚀 CNKI文献自动搜索工具 (增强版)")
    print("=" * 70)
    print("💡 功能：自动输入标题搜索，显示文献详情，等待手动下载")
    print()
    
    while True:
        ris_file = input("📁 请输入RIS文件路径: ").strip()
        
        if not ris_file:
            print("❌ 请输入有效的文件路径")
            continue
        
        # 去除可能的引号
        ris_file = ris_file.strip('"').strip("'")
        
        # 检查文件是否存在
        if not os.path.exists(ris_file):
            print(f"❌ 文件不存在: {ris_file}")
            print("💡 请检查文件路径是否正确")
            continue
        
        # 检查文件扩展名
        if not ris_file.lower().endswith('.ris'):
            print(f"⚠️  警告: 文件扩展名不是.ris，是否继续？")
            confirm = input("输入 y 继续，其他键重新输入: ").strip().lower()
            if confirm != 'y':
                continue
        
        print(f"✅ 找到RIS文件: {ris_file}")
        return ris_file


def main():
    # 交互式获取RIS文件路径
    ris_file = get_ris_file_path()
    
    print()
    print("=" * 70)
    print(f"📁 使用的RIS文件: {ris_file}")
    
    # 提取文献信息
    papers = extract_papers_from_ris(ris_file)
    if not papers:
        print("❌ 无法从RIS文件中提取文献信息，程序退出")
        return
    
    print(f"📚 从RIS文件中找到 {len(papers)} 篇文献")
    
    # 显示前5篇预览
    print("\n📋 文献列表预览（前5篇）:")
    for i, paper in enumerate(papers[:5], 1):
        print(f"  {i}. {paper['title'][:70]}...")
        print(f"     {format_paper_info(paper)}")
        print()
    if len(papers) > 5:
        print(f"  ... 还有 {len(papers)-5} 篇")
    
    # 询问处理范围
    total_papers = len(papers)
    start_index, end_index = get_download_range(total_papers, papers)
    
    # 计算实际要处理的文献
    papers_to_process = papers[start_index-1:end_index]
    actual_count = len(papers_to_process)
    
    print(f"\n🎯 将处理第 {start_index} 到第 {end_index} 篇文献 (共 {actual_count} 篇)")
    print("\n⚠️  注意：每次搜索后程序会尝试自动下载，如失败则提供手动指引")
    print("🔧 优化：首次找到搜索元素后会缓存位置，后续搜索更快")
    
    # 设置 Edge 启动选项
    edge_options = Options()
    edge_options.add_argument("--start-maximized")
    edge_options.add_experimental_option("detach", True)
    
    # 启动浏览器
    try:
        print("\n🌐 正在启动浏览器...")
        driver = webdriver.Edge(
            service=Service(EdgeChromiumDriverManager().install()), 
            options=edge_options
        )
        print("✅ 浏览器启动成功")
    except Exception as e:
        print(f"❌ 浏览器启动失败：{e}")
        return
    
    try:
        # 打开CNKI搜索页面
        print("📖 正在打开CNKI搜索页面...")
        driver.get("https://kns.cnki.net/kns8s/search")
        time.sleep(3)
        
        print("✅ CNKI搜索页面已打开")
        print("�� 如果需要登录，请先手动登录，然后回到终端")
        input("登录完成后按回车键开始搜索...")
        
        # 开始搜索指定范围的文献
        success_count = 0
        
        for idx, paper in enumerate(papers_to_process):
            # 计算在原始列表中的实际位置（用于显示）
            actual_position = start_index + idx
            if search_paper_on_cnki(driver, paper, actual_position, total_papers):
                success_count += 1
        
        print(f"\n🎉 指定范围的文献处理完成！")
        print(f"📊 成功处理: {success_count}/{actual_count} 篇文献 (第{start_index}-{end_index}篇)")
        print("💾 请检查下载文件夹确认文件是否下载完整")
        
        # 提示剩余文献
        if end_index < total_papers:
            remaining = total_papers - end_index
            print(f"📝 提示: 还有 {remaining} 篇文献未处理 (第{end_index+1}-{total_papers}篇)")
        
    except KeyboardInterrupt:
        print("\n⚠️  用户中断程序")
        current_processed = success_count
        print(f"💡 已处理 {current_processed} 篇，程序被中断")
        if current_processed < actual_count:
            remaining_in_range = actual_count - current_processed
            next_position = start_index + current_processed
            print(f"📝 提示: 当前范围还有 {remaining_in_range} 篇未处理，下次可从第 {next_position} 篇开始")
    except Exception as e:
        print(f"❌ 程序出错：{e}")
    finally:
        print("\n🔄 程序即将结束...")
        print("💡 浏览器将保持打开状态，你可以继续手动操作")
        print("如需关闭浏览器，请手动关闭")

def get_download_range(total_papers, papers):
    """获取用户指定的下载范围"""
    print(f"\n📋 处理范围设置 (总共 {total_papers} 篇文献)")
    print("=" * 50)
    
    while True:
        try:
            # 获取起始位置
            start_input = input(f"请输入开始处理的文献编号 (1-{total_papers}): ").strip()
            if not start_input:
                print("❌ 请输入有效的起始编号")
                continue
            
            start_index = int(start_input)
            if start_index < 1 or start_index > total_papers:
                print(f"❌ 起始编号必须在 1-{total_papers} 范围内")
                continue
            
            # 获取结束位置
            end_input = input(f"请输入结束处理的文献编号 ({start_index}-{total_papers}): ").strip()
            if not end_input:
                print("❌ 请输入有效的结束编号")
                continue
            
            end_index = int(end_input)
            if end_index < start_index or end_index > total_papers:
                print(f"❌ 结束编号必须在 {start_index}-{total_papers} 范围内")
                continue
            
            # 确认范围
            count = end_index - start_index + 1
            print(f"\n✅ 确认处理范围:")
            print(f"   📍 起始位置: 第 {start_index} 篇")
            print(f"   📍 结束位置: 第 {end_index} 篇")
            print(f"   📊 总计处理: {count} 篇文献")
            
            # 显示将要处理的文献预览
            if count <= 5:
                print(f"\n📋 将要处理的文献:")
                for i in range(start_index, end_index + 1):
                    paper = papers[i-1]  # 转换为0基索引
                    print(f"  {i}. {paper['title'][:60]}...")
            else:
                print(f"\n📋 将要处理的文献范围预览:")
                # 显示前3篇
                for i in range(start_index, min(start_index + 3, end_index + 1)):
                    paper = papers[i-1]
                    print(f"  {i}. {paper['title'][:60]}...")
                if count > 3:
                    print(f"  ... 还有 {count - 3} 篇")
            
            confirm = input(f"\n确认处理这 {count} 篇文献吗？(y/n): ").strip().lower()
            if confirm == 'y':
                return start_index, end_index
            else:
                print("🔄 重新设置处理范围...")
                continue
                
        except ValueError:
            print("❌ 请输入有效的数字")
            continue
        except KeyboardInterrupt:
            print("\n⚠️  用户取消操作")
            sys.exit(0)

if __name__ == "__main__":
    main() 