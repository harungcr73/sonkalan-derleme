# Yalnız uygulama hedefini elle imzalamaya geçirir (SPM paket hedeflerine dokunmaz).
# Kullanım: ruby manual_signing.rb Proje.xcodeproj TEAM PROFIL_ADI
require "xcodeproj"

path, team, profile = ARGV
project = Xcodeproj::Project.open(path)
target = project.native_targets.find { |t| t.product_type == "com.apple.product-type.application" }
abort "Uygulama hedefi bulunamadı" unless target
target.build_configurations.each do |c|
  s = c.build_settings
  s["CODE_SIGN_STYLE"] = "Manual"
  s["DEVELOPMENT_TEAM"] = team
  s["CODE_SIGN_IDENTITY"] = "iPhone Distribution"
  s["CODE_SIGN_IDENTITY[sdk=iphoneos*]"] = "iPhone Distribution"
  s["PROVISIONING_PROFILE_SPECIFIER"] = profile
  s.delete("PROVISIONING_PROFILE")
end
project.save
puts "#{target.name}: elle imzalama -> #{profile}"
