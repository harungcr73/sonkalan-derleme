# Uygulama adını telefonun diline göre gösterir: <dil>.lproj/InfoPlist.strings
# Kullanım: ruby uygulama_adi.rb build/Proje.xcodeproj
require "xcodeproj"
require "json"
yol = ARGV[0]
proje = Xcodeproj::Project.open(yol)
hedef = File.join(File.dirname(yol), File.basename(yol, ".xcodeproj"))
grup = proje.objects.find { |o| o.isa == "PBXVariantGroup" && o.name == "InfoPlist.strings" }
abort "InfoPlist.strings grubu yok" unless grup
JSON.parse(File.read("listing.json", encoding: "utf-8")).each do |dil, m|
  kod = { "pt-BR" => "pt-BR", "zh-Hans" => "zh-Hans" }.fetch(dil, dil.split("-")[0])
  Dir.mkdir("#{hedef}/#{kod}.lproj") unless Dir.exist?("#{hedef}/#{kod}.lproj")
  File.write("#{hedef}/#{kod}.lproj/InfoPlist.strings", "\"CFBundleDisplayName\" = \"#{(m[0] =~ /[:：]/ ? m[0].split(/[:：]/)[0].strip + "!" : m[0][/\A.*?[!！]/] || m[0])}\";\n")
  unless grup.children.any? { |c| c.path == "#{kod}.lproj/InfoPlist.strings" }
    r = grup.new_reference("#{kod}.lproj/InfoPlist.strings")
    r.name = kod
    r.last_known_file_type = "text.plist.strings"
  end
  proje.root_object.known_regions |= [kod]
end
proje.save
puts "uygulama adları: #{grup.children.map(&:name).join(" ")}"
