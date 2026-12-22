<?php

namespace App\Http\Controllers\Api;

use App\Http\Controllers\Api\Controller;
use Illuminate\Http\Request;
use App\Http\Requests\MotifRequest;
use App\Models\MyPattern;
use App\Models\Type;
use App\User;
use App\Transformers\MotifTransformer;
use Illuminate\Validation\Rule;

class MotifController extends Controller
{
    public function save(MotifRequest $request) {
        $name = $request->name;
        $width = $request->width;
        $height = $request->height;
        $meta = $request->metadata;
        $type = Type::where('type', $request->type)->first()->id;
        
        if ($request->thumbnail != null) {
            $thumbnail = $request->thumbnail;
            $thumbnailExt = explode('/', mime_content_type($thumbnail))[1];
            $thumbnailStr = str_replace("data:image/{$thumbnailExt};base64,", '', $thumbnail);
        }
        
        $slug = \Str::slug($name, '-');
        $metaFolder = 'motif/' . \Auth::id() . '/meta';
        $thumbnailFolder = 'motif/' . \Auth::id() . '/thumbnail';
        
        if (isset($request->id)) {
            $motif = MyPattern::findOrFail($request->id);
            
            $motif->name = $name;
            
            if ($motif->isDirty('name')) {
                $slug = \Str::slug($request->name, '-');
                \Storage::disk('public')->delete($motif->thumbnail_url);
            } else {
                $pathInfo = pathinfo($motif->thumbnail_url);
                $slug = $pathInfo['filename'];
            }
            
            if (isset($thumbnail)) {
                $thumbnailPath = "{$thumbnailFolder}/{$slug}.{$thumbnailExt}";
                \Storage::disk('public')->put($thumbnailPath, base64_decode($thumbnailStr));
                // $thumbnailPath = $thumbnail->storeAs($thumbnailFolder, $slug . $thumbnailExt,'public');
                $motif->thumbnail_url = $thumbnailPath;
            }
            
            $motif->width = $width;
            $motif->height = $height;
            $motif->meta = $meta;
            
            $motif->save();
            $motif->touch();
        } else {
            $thumbfiles = \Storage::files('public/' . $thumbnailFolder);

            $searchQuery = preg_grep('/'. $slug .'/', $thumbfiles);
            $existedMeta = count($searchQuery);
            
            if ($existedMeta > 0) {
                for ($i=1; $i <= $existedMeta+3 ; $i++) { 
                    $newSlug = $slug . '-' . $i;
                    if (empty(preg_grep("/{$newSlug}/", $searchQuery))) {
                        break;
                    }
                }
                $slug = $newSlug;
            }
            
            if (isset($thumbnail)) {
                $thumbnailPath = "{$thumbnailFolder}/{$slug}.{$thumbnailExt}";
                \Storage::disk('public')->put($thumbnailPath, base64_decode($thumbnailStr));
                // $thumbnailPath = $thumbnail->storeAs($thumbnailFolder, $slug . $thumbnailExt,'public');
            } else {
                $thumbnailPath = 'public/' . time() . '.png';
            }
            
            $motif = MyPattern::create([
                'name' => $name,
                'width' => $width,
                'height' => $height,
                'user_id' => \Auth::id(),
                'meta' => $meta,
                'thumbnail_url' => $thumbnailPath,
                'type_id' => $type
            ]);
        }
        
        return fractal($motif, new MotifTransformer())->respond();
    }

    public function load(Request $request) {
        $motif = MyPattern::findOrFail($request->id);

        return fractal($motif, new MotifTransformer())->respond();
    }
    
    public function all(Request $request) {
        $request->validate([
            'type' => [Rule::in(['Sadum', 'Harungguan', 'Puca', 'ATBM'])]
        ]);
        
        if ($request->has('type')) {
            $motifs = User::find(\Auth::id())->patterns()->whereHas('type', function($q) use($request) {
                $q->where('type', $request->type);
            })->orderBy('created_at', 'desc')->orderBy('updated_at', 'desc')->get();
        } else {
            $motifs = User::find(\Auth::id())->patterns()->orderBy('created_at', 'desc')->orderBy('updated_at', 'desc')->get();
        }

        return fractal($motifs, new MotifTransformer())->respond();
    }
}
